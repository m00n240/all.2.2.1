"""서비스 계층: 가계부의 규칙을 담당한다. 입력(input)과 출력(print)은 하지 않는다."""
import calendar
import csv
import heapq
import os
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from . import validators as v
from .errors import AppError, DataFileError, NotFoundError, ValidationError
from .models import ImportReport, MonthlySummary, RecurringRule, SearchFilter, Transaction
from .storage import (
    BudgetStore,
    CategoryStore,
    RecurringStore,
    TransactionRepository,
    id_number,
)

DEFAULT_CATEGORIES = ("식비", "교통", "쇼핑", "구독", "코디세이", "용돈", "기타")
CSV_COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED_COLUMNS = CSV_COLUMNS[:4]
REPORT_NAME = "import_report.txt"


def latest_key(tx: Transaction) -> tuple[str, int]:
    """최신순 기준: 날짜가 같으면 나중에 등록한 거래가 더 최신이다."""
    return tx.date, id_number(tx.id)


class BudgetService:
    """가계부 규칙을 책임진다. 저장은 저장소 클래스에 맡기고, 화면 출력은 하지 않는다."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.transactions = TransactionRepository(data_dir)
        self.categories = CategoryStore(data_dir)
        self.budgets = BudgetStore(data_dir)
        self.recurring = RecurringStore(data_dir)

    def initialize(self) -> bool:
        """저장 파일과 기본 카테고리를 준비한다. 새로 만든 것이 있으면 True."""
        stores = (self.transactions, self.categories, self.budgets, self.recurring)
        created = [store.file.create_if_missing() for store in stores]
        if not self.categories.names():
            self.categories.save(DEFAULT_CATEGORIES)
            return True
        return any(created)

    # ---------- 거래 ----------
    def add_transaction(
        self,
        *,
        date: str,
        type: str,
        category: str,
        amount: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
    ) -> Transaction:
        self.require_category(category)
        tx_id = self.transactions.make_id(self.transactions.next_number())
        tx = Transaction(tx_id, type, date, amount, category, memo, tags)
        self.transactions.add(tx)
        return tx

    def latest(self, limit: int) -> list[Transaction]:
        """한 건씩 읽으면서 최신 limit건만 메모리에 남긴다."""
        return heapq.nlargest(limit, self.transactions.stream(), key=latest_key)

    def filter(self, condition: SearchFilter) -> Iterator[Transaction]:
        """제너레이터: 조건에 맞는 거래만 한 건씩 넘겨준다."""
        if (
            condition.date_from
            and condition.date_to
            and condition.date_from > condition.date_to
        ):
            raise ValidationError(
                "시작일이 종료일보다 늦습니다.", "--from 과 --to 의 순서를 확인하세요."
            )
        for tx in self.transactions.stream():
            if condition.matches(tx):
                yield tx

    def search(self, condition: SearchFilter) -> list[Transaction]:
        """조건에 맞는 거래만 모아서 최신순으로 정렬한다."""
        return sorted(self.filter(condition), key=latest_key, reverse=True)

    def update_transaction(self, tx_id: str, changes: dict[str, Any]) -> Transaction:
        tx = self._get_transaction(tx_id)
        if "category" in changes:
            self.require_category(changes["category"])
        updated = replace(tx, **changes)
        self.transactions.replace(updated)
        return updated

    def delete_transaction(self, tx_id: str) -> None:
        self._get_transaction(tx_id)
        self.transactions.delete(tx_id)

    def _get_transaction(self, tx_id: str) -> Transaction:
        tx = self.transactions.find(tx_id)
        if tx is None:
            raise NotFoundError(
                f"없는 데이터입니다: id={tx_id}", "list 명령으로 거래 id를 확인하세요."
            )
        return tx

    # ---------- 요약 / 예산 ----------
    def summarize(self, month: str, top: int) -> MonthlySummary:
        count = 0
        totals: Counter[str] = Counter()  # 타입별 합계
        by_category: Counter[str] = Counter()  # 카테고리별 지출 합계
        for tx in self.filter(SearchFilter(month=month)):
            count += 1
            totals[tx.type] += tx.amount
            if tx.type == "expense":
                by_category[tx.category] += tx.amount
        return MonthlySummary(
            month=month,
            count=count,
            income=totals["income"],
            expense=totals["expense"],
            top_expenses=by_category.most_common(top),
            budget=self.budgets.all().get(month),
        )

    # ---------- 카테고리 ----------
    def require_category(self, name: str) -> None:
        names = self.categories.names()
        if name not in names:
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: '{name}'",
                f"등록된 카테고리: {', '.join(names)} (추가: category add)",
            )

    def add_category(self, name: str) -> None:
        names = self.categories.names()
        if name in names:
            raise ValidationError(
                f"이미 있는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요."
            )
        self.categories.save([*names, name])

    def remove_category(self, name: str) -> None:
        """사용 중인 카테고리는 삭제를 막는다."""
        names = self.categories.names()
        if name not in names:
            raise NotFoundError(
                f"없는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요."
            )
        used = sum(1 for _ in self.filter(SearchFilter(category=name)))
        if used:
            raise ValidationError(
                f"'{name}' 카테고리를 사용하는 거래가 {used}건 있어 삭제할 수 없습니다.",
                "해당 거래를 update 로 다른 카테고리로 바꾸거나 delete 로 지운 뒤 다시 시도하세요.",
            )
        if any(rule.category == name for rule in self.recurring.all()):
            raise ValidationError(
                f"'{name}' 카테고리를 사용하는 반복 내역이 있어 삭제할 수 없습니다.",
                "recurring list 로 확인하고 recurring remove 로 먼저 지우세요.",
            )
        if len(names) == 1:
            raise ValidationError(
                "마지막 카테고리는 삭제할 수 없습니다.", "다른 카테고리를 먼저 추가하세요."
            )
        self.categories.save(n for n in names if n != name)

    # ---------- CSV 가져오기 / 내보내기 ----------
    def import_csv(self, path: Path, strict: bool = False) -> ImportReport:
        """CSV의 거래를 한꺼번에 등록한다.

        기본: 올바른 행만 저장하고, 잘못된 행은 건너뛴다(부분 성공).
        strict: 잘못된 행이 하나라도 있으면 한 건도 저장하지 않는다(전체 롤백).
        """
        imported = 0
        skipped: list[str] = []
        known = set(self.categories.names())
        first_number = self.transactions.next_number()

        def read_rows() -> Iterator[Transaction]:
            nonlocal imported
            # utf-8-sig: 엑셀이 파일 맨 앞에 붙이는 표시(BOM)가 있어도 읽을 수 있다
            with path.open(encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file)
                missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
                if missing:
                    raise DataFileError(
                        f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                        f"첫 줄을 이렇게 써 주세요: {','.join(CSV_COLUMNS)}",
                    )
                for row in reader:
                    try:
                        category = v.parse_category_name(row["category"] or "")
                        if category not in known:
                            raise ValidationError(f"등록되지 않은 카테고리입니다: '{category}'")
                        tx = Transaction(
                            id=self.transactions.make_id(first_number + imported),
                            type=v.parse_type(row["type"] or ""),
                            date=v.parse_date(row["date"] or ""),
                            amount=v.parse_amount(row["amount"] or ""),
                            category=category,
                            memo=v.parse_memo(row.get("memo") or ""),
                            tags=v.parse_tags(row.get("tags") or ""),
                        )
                    except AppError as error:
                        skipped.append(f"{reader.line_num}번째 줄: {error.message}")
                        continue
                    imported += 1
                    yield tx
            if strict and skipped:
                # 임시 파일을 교체하기 전에 멈추므로 원본에는 한 건도 반영되지 않는다
                raise ValidationError(
                    f"잘못된 행이 {len(skipped)}개 있어 한 건도 저장하지 않았습니다(전체 롤백).",
                    f"이유는 {self.data_dir / REPORT_NAME} 에서 확인하고 고친 뒤 다시 실행하세요.",
                )

        try:
            self.transactions.add_many(read_rows())
        except FileNotFoundError:
            raise NotFoundError(
                f"가져올 파일이 없습니다: {path}", "파일 이름과 위치를 확인하세요."
            ) from None
        except (UnicodeDecodeError, csv.Error):
            raise DataFileError(
                f"CSV 파일을 읽을 수 없습니다: {path}", "UTF-8 인코딩의 CSV로 저장했는지 확인하세요."
            ) from None
        finally:
            report_path = self._write_import_report(path, skipped)
        return ImportReport(imported, skipped, report_path)

    def _write_import_report(self, source: Path, skipped: list[str]) -> Path | None:
        """건너뛴 행이 있으면 줄 번호와 이유를 리포트 파일로 남긴다."""
        report_path = self.data_dir / REPORT_NAME
        if not skipped:
            report_path.unlink(missing_ok=True)  # 지난번 리포트와 헷갈리지 않게 지운다
            return None
        lines = [f"파일: {source}", f"잘못된 행: {len(skipped)}개", *skipped]
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return report_path

    def export_csv(self, path: Path, condition: SearchFilter) -> int:
        """조건에 맞는 거래를 CSV로 저장하고 건수를 돌려준다."""
        if not path.parent.is_dir():
            raise NotFoundError(f"저장할 폴더가 없습니다: {path.parent}", "폴더를 먼저 만들어 주세요.")
        count = 0
        temp = path.with_name(path.name + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(CSV_COLUMNS)
                for tx in self.filter(condition):
                    writer.writerow(
                        [tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags)]
                    )
                    count += 1
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
        return count

    # ---------- 보너스: 백업 ----------
    def backup(self) -> Path:
        """저장 파일을 모두 묶어 backups/backup_날짜_시간.zip 으로 만든다."""
        folder = self.data_dir / "backups"
        folder.mkdir(exist_ok=True)
        path = folder / f"backup_{datetime.now():%Y%m%d_%H%M%S_%f}.zip"
        with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(self.data_dir.glob("*.jsonl")):
                archive.write(file, file.name)
        return path

    # ---------- 보너스: 반복 내역 ----------
    def add_recurring(
        self,
        *,
        day: int,
        type: str,
        category: str,
        amount: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
    ) -> RecurringRule:
        self.require_category(category)
        # 지운 규칙의 id를 다시 쓰면 예전 거래와 헷갈리므로, 거래에 남은 규칙 id도 확인한다
        used = [id_number(rule.id) for rule in self.recurring.all()]
        used.append(
            max((id_number(tx.recurring_id) for tx in self.transactions.stream()), default=0)
        )
        rule = RecurringRule(f"RC-{max(used) + 1:03d}", day, type, amount, category, memo, tags)
        self.recurring.add(rule)
        return rule

    def remove_recurring(self, rule_id: str) -> None:
        if all(rule.id != rule_id for rule in self.recurring.all()):
            raise NotFoundError(
                f"없는 반복 내역입니다: id={rule_id}", "recurring list 로 id를 확인하세요."
            )
        self.recurring.delete(rule_id)

    def apply_recurring(self, month: str) -> tuple[list[Transaction], int]:
        """규칙대로 거래를 만든다. 그 달에 이미 만든 규칙은 건너뛴다."""
        rules = self.recurring.all()
        if not rules:
            raise NotFoundError("등록된 반복 내역이 없습니다.", "recurring add 로 먼저 등록하세요.")
        done = {tx.recurring_id for tx in self.filter(SearchFilter(month=month))}
        targets = [rule for rule in rules if rule.id not in done]
        year, month_number = map(int, month.split("-"))
        last_day = calendar.monthrange(year, month_number)[1]
        first_number = self.transactions.next_number()
        created = [
            Transaction(
                id=self.transactions.make_id(first_number + index),
                type=rule.type,
                date=f"{month}-{min(rule.day, last_day):02d}",  # 31일이 없는 달은 말일로
                amount=rule.amount,
                category=rule.category,
                memo=rule.memo,
                tags=rule.tags,
                recurring_id=rule.id,
            )
            for index, rule in enumerate(targets)
        ]
        if created:
            self.transactions.add_many(created)
        return created, len(rules) - len(targets)
