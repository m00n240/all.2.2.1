"""저장소 계층: JSONL 파일 읽기/쓰기만 담당한다."""
import json
import os
from collections.abc import Generator, Iterable, Iterator
from contextlib import closing
from itertools import chain
from pathlib import Path
from typing import Any

from .errors import AppError, DataFileError
from .models import RecurringRule, Transaction
from .validators import parse_amount, parse_month

Row = dict[str, Any]


def id_number(item_id: str) -> int:
    """'TX-000012' -> 12"""
    digits = item_id.rpartition("-")[2]
    return int(digits) if digits.isdecimal() else 0


class JsonlFile:
    """JSONL(한 줄에 JSON 1개) 파일 하나를 다룬다."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def create_if_missing(self) -> bool:
        """파일이 없으면 빈 파일을 만들고 True를 돌려준다."""
        if self.path.exists():
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()
        return True

    def stream(self) -> Iterator[Row]:
        """제너레이터: 파일 전체를 올리지 않고 한 줄씩 읽어 넘겨준다."""
        with self.path.open(encoding="utf-8") as file:
            for line_no, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    row = None
                if not isinstance(row, dict):
                    raise self.broken_line(line_no)
                yield row

    def broken_line(self, line_no: int | None = None) -> DataFileError:
        where = f" {line_no}번째 줄" if line_no else ""
        return DataFileError(
            f"저장 파일이 손상되었습니다: {self.path}{where}",
            "해당 줄을 고치거나 backups 폴더의 백업 파일로 복구하세요.",
        )

    def append(self, row: Row) -> None:
        """파일 끝에 한 줄을 추가한다."""
        with self.path.open("ab+") as file:
            if file.tell() > 0:
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":  # 직접 편집해서 마지막 줄바꿈이 없는 경우
                    file.write(b"\n")
            file.write(self._to_line(row).encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())

    def rewrite(self, rows: Iterable[Row]) -> None:
        """임시 파일에 전부 쓴 뒤 이름을 바꿔 한 번에 교체한다(원자적 교체).

        쓰는 도중 문제가 생겨도 원본 파일은 그대로 남는다.
        """
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as file:
                for row in rows:
                    file.write(self._to_line(row))
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)

    @staticmethod
    def _to_line(row: Row) -> str:
        return json.dumps(row, ensure_ascii=False) + "\n"


class TransactionRepository:
    """거래 저장소 (transactions.jsonl). 읽기/쓰기만 하고, 요약 같은 규칙은 모른다."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / "transactions.jsonl")

    def stream(self) -> Generator[Transaction, None, None]:
        for row in self.file.stream():
            try:
                yield Transaction.from_dict(row)
            except (KeyError, TypeError, AppError):
                raise self.file.broken_line() from None

    def find(self, tx_id: str) -> Transaction | None:
        with closing(self.stream()) as transactions:
            return next((tx for tx in transactions if tx.id == tx_id), None)

    def next_number(self) -> int:
        """id만 필요하므로 Transaction으로 바꾸지 않고 읽어서 시간을 줄인다."""
        rows = self.file.stream()
        return max((id_number(str(row.get("id", ""))) for row in rows), default=0) + 1

    @staticmethod
    def make_id(number: int) -> str:
        return f"TX-{number:06d}"

    def add(self, tx: Transaction) -> None:
        self.file.append(tx.to_dict())

    def add_many(self, new_items: Iterable[Transaction]) -> None:
        """기존 거래 뒤에 여러 건을 붙인다. 중간에 실패하면 한 건도 반영되지 않는다."""
        self.file.rewrite(chain(self.file.stream(), (tx.to_dict() for tx in new_items)))

    def replace(self, new_tx: Transaction) -> None:
        new_row = new_tx.to_dict()  # 바뀌지 않는 거래는 읽은 그대로 다시 쓴다
        self.file.rewrite(
            new_row if row.get("id") == new_tx.id else row for row in self.file.stream()
        )

    def delete(self, tx_id: str) -> None:
        self.file.rewrite(row for row in self.file.stream() if row.get("id") != tx_id)


class CategoryStore:
    """카테고리 저장소 (categories.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / "categories.jsonl")

    def names(self) -> list[str]:
        try:
            return [str(row["name"]) for row in self.file.stream()]
        except KeyError:
            raise self.file.broken_line() from None

    def save(self, names: Iterable[str]) -> None:
        self.file.rewrite({"name": name} for name in names)


class BudgetStore:
    """월 예산 저장소 (budgets.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / "budgets.jsonl")

    def all(self) -> dict[str, int]:
        try:
            return {
                parse_month(str(row["month"])): parse_amount(str(row["amount"]))
                for row in self.file.stream()
            }
        except (KeyError, AppError):
            raise self.file.broken_line() from None

    def set(self, month: str, amount: int) -> None:
        budgets = self.all() | {month: amount}
        self.file.rewrite({"month": m, "amount": a} for m, a in sorted(budgets.items()))


class RecurringStore:
    """반복 내역 규칙 저장소 (recurring.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / "recurring.jsonl")

    def all(self) -> list[RecurringRule]:
        try:
            return [RecurringRule.from_dict(row) for row in self.file.stream()]
        except (KeyError, TypeError, AppError):
            raise self.file.broken_line() from None

    def add(self, rule: RecurringRule) -> None:
        self.file.append(rule.to_dict())

    def delete(self, rule_id: str) -> None:
        self.file.rewrite(r.to_dict() for r in self.all() if r.id != rule_id)
