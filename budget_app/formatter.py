"""출력 모양 담당: 외부 라이브러리 없이 문자열로 표를 만든다."""
import unicodedata
from collections.abc import Iterable, Sequence

from .models import MonthlySummary, RecurringRule, Transaction


def won(amount: int) -> str:
    return f"{amount:,}원"


def text_width(text: str) -> int:
    """화면에서 차지하는 칸 수. 한글은 2칸, 영어와 숫자는 1칸이다."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def pad(text: str, width: int, right: bool = False) -> str:
    space = " " * (width - text_width(text))
    return space + text if right else text + space


def make_table(
    headers: Sequence[str], rows: Iterable[Sequence[str]], right: Sequence[str] = ()
) -> str:
    """right에 적은 이름의 열은 오른쪽 정렬한다."""
    body = list(rows)
    widths = [max(text_width(cell) for cell in column) for column in zip(headers, *body)]

    def line(cells: Sequence[str]) -> str:
        return " | ".join(
            pad(cell, width, name in right)
            for cell, width, name in zip(cells, widths, headers)
        ).rstrip()

    return "\n".join([line(headers), "-+-".join("-" * w for w in widths), *map(line, body)])


def transactions_table(items: Iterable[Transaction]) -> str:
    rows = [
        (tx.id, tx.date, tx.type, tx.category, f"{tx.amount:,}", tx.memo, ",".join(tx.tags))
        for tx in items
    ]
    headers = ("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그")
    return make_table(headers, rows, right=("금액",))


def recurring_table(rules: Iterable[RecurringRule]) -> str:
    rows = [
        (r.id, f"매달 {r.day}일", r.type, r.category, f"{r.amount:,}", r.memo, ",".join(r.tags))
        for r in rules
    ]
    headers = ("ID", "반복일", "타입", "카테고리", "금액", "메모", "태그")
    return make_table(headers, rows, right=("금액",))


def summary_text(s: MonthlySummary) -> str:
    lines = [f"[{s.month} 요약]"]
    if s.count == 0:
        lines.append("데이터 없음")
    else:
        lines += [
            f"총 수입: {won(s.income)}",
            f"총 지출: {won(s.expense)}",
            f"잔액: {won(s.balance)}",
        ]
    if s.budget is not None:
        lines.append(f"예산: {won(s.budget)} (사용률 {s.budget_rate:.1f}%)")
        if s.expense > s.budget:
            lines.append(f"[경고] 예산을 {won(s.expense - s.budget)} 초과했습니다!")
    if s.top_expenses:
        lines += ["", f"지출 TOP {len(s.top_expenses)}"]
        rows = [
            (f"{rank})", name, won(amount))
            for rank, (name, amount) in enumerate(s.top_expenses, start=1)
        ]
        name_width = max(text_width(row[1]) for row in rows)
        amount_width = max(text_width(row[2]) for row in rows)
        lines += [
            f"{rank} {pad(name, name_width)}  {pad(amount, amount_width, right=True)}"
            for rank, name, amount in rows
        ]
    return "\n".join(lines)
