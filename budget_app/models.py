"""모델 계층: 데이터가 어떤 모양인지 정의한다. 파일이나 화면은 전혀 모른다."""
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import validators as v


@dataclass(frozen=True)
class Transaction:
    """거래 1건. 값의 모양과 형식만 책임지고, 어디에 저장되는지는 모른다."""

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()
    recurring_id: str = ""  # 반복 내역으로 자동 생성된 거래면 규칙 id가 들어간다

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "Transaction":
        """파일에서 읽은 값도 다시 검증해서 잘못된 데이터가 섞이지 않게 한다."""
        return cls(
            id=str(row["id"]),
            type=v.parse_type(str(row["type"])),
            date=v.parse_date(str(row["date"])),
            amount=v.parse_amount(str(row["amount"])),
            category=str(row["category"]),
            memo=str(row.get("memo", "")),
            tags=tuple(row.get("tags", ())),
            recurring_id=str(row.get("recurring_id", "")),
        )


@dataclass(frozen=True)
class RecurringRule:
    """매달 반복되는 내역(월급, 월세 등)의 규칙 1건."""

    id: str
    day: int
    type: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "RecurringRule":
        return cls(
            id=str(row["id"]),
            day=v.parse_day(str(row["day"])),
            type=v.parse_type(str(row["type"])),
            amount=v.parse_amount(str(row["amount"])),
            category=str(row["category"]),
            memo=str(row.get("memo", "")),
            tags=tuple(row.get("tags", ())),
        )


@dataclass(frozen=True)
class SearchFilter:
    """검색 조건. None인 조건은 검사하지 않는다."""

    date_from: str | None = None
    date_to: str | None = None
    month: str | None = None
    category: str | None = None
    type: str | None = None
    keyword: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        # YYYY-MM-DD 형식은 문자열로 비교해도 날짜 순서와 같다
        return (
            (self.date_from is None or tx.date >= self.date_from)
            and (self.date_to is None or tx.date <= self.date_to)
            and (self.month is None or tx.date.startswith(self.month))
            and (self.category is None or tx.category == self.category)
            and (self.type is None or tx.type == self.type)
            and (self.keyword is None or self.keyword.lower() in tx.memo.lower())
            and (self.tag is None or self.tag in tx.tags)
        )


@dataclass(frozen=True)
class ImportReport:
    """CSV 가져오기 결과."""

    imported: int
    skipped: list[str]  # 건너뛴 행의 줄 번호와 이유
    report_path: Path | None  # 건너뛴 행이 있을 때만 만드는 리포트 파일


@dataclass(frozen=True)
class MonthlySummary:
    """월별 요약 결과."""

    month: str
    count: int
    income: int
    expense: int
    top_expenses: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def budget_rate(self) -> float | None:
        """예산 사용률(%). 예산이 없으면 None."""
        return None if self.budget is None else self.expense / self.budget * 100
