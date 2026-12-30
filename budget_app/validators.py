"""입력 검증. 문자열을 받아 올바른 값으로 바꾸고, 잘못되면 ValidationError를 낸다."""
import re
from datetime import date

from .errors import ValidationError

TYPES = ("income", "expense")


def parse_date(text: str) -> str:
    text = text.strip()
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError
        date.fromisoformat(text)  # 2024-13-40 같은 없는 날짜를 걸러 낸다
    except ValueError:
        raise ValidationError(
            "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15"
        ) from None
    return text


def parse_month(text: str) -> str:
    text = text.strip()
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", text):
            raise ValueError
        date.fromisoformat(f"{text}-01")
    except ValueError:
        raise ValidationError(
            "월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01"
        ) from None
    return text


def parse_type(text: str) -> str:
    text = text.strip().lower()
    if text not in TYPES:
        raise ValidationError(
            f"허용되지 않은 타입입니다: '{text}'", "income 또는 expense 를 입력하세요."
        )
    return text


def parse_amount(text: str) -> int:
    digits = text.strip().replace(",", "")
    if not re.fullmatch(r"[0-9]{1,15}", digits) or int(digits) == 0:
        raise ValidationError(
            "금액은 1 이상의 정수여야 합니다.", "예: 15000 (음수, 0, 소수는 안 됩니다)"
        )
    return int(digits)


def parse_count(text: str) -> int:
    """--limit, --top 처럼 개수를 받는 옵션용."""
    if not re.fullmatch(r"[0-9]{1,9}", text.strip()) or int(text) == 0:
        raise ValidationError("개수는 1 이상의 정수여야 합니다.", "예: 10")
    return int(text)


def parse_day(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,2}", text.strip()) or not 1 <= int(text) <= 31:
        raise ValidationError("날짜(일)는 1~31 사이여야 합니다.", "예: 매달 25일이면 25")
    return int(text)


def parse_category_name(text: str) -> str:
    name = parse_memo(text)
    if not name:
        raise ValidationError("카테고리명이 비어 있습니다.", "예: food")
    if len(name) > 20:
        raise ValidationError("카테고리명이 너무 깁니다.", "20자 이하로 입력하세요.")
    return name


def parse_memo(text: str) -> str:
    """줄바꿈이나 연속 공백을 한 칸으로 정리한다."""
    return " ".join(text.split())


def parse_tags(text: str) -> tuple[str, ...]:
    """'meal, 점심,meal' -> ('meal', '점심'). 빈 값과 중복은 뺀다."""
    names = (parse_memo(part) for part in text.split(","))
    return tuple(dict.fromkeys(name for name in names if name))
