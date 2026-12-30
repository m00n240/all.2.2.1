"""CLI 계층: 명령어를 해석하고, 입력을 받고, 결과를 출력한다."""
import argparse
import io
import logging
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NoReturn, TypeVar

from . import formatter as fmt
from . import validators as v
from .decorators import handle_errors, log_call, measure_time, print_error
from .errors import AppError, UsageError
from .models import SearchFilter
from .services import BudgetService

T = TypeVar("T")
Args = argparse.Namespace


# ---------- 대화형 입력 ----------
def ask(prompt: str, parser: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 물어본다."""
    while True:
        try:
            return parser(input(prompt))
        except AppError as error:
            print_error(error.message, error.hint)


def ask_category(service: BudgetService) -> str:
    """등록된 카테고리를 받을 때까지 묻고, 없는 이름이면 바로 등록할지 물어본다."""
    print(f"등록된 카테고리: {', '.join(service.categories.names())}")
    while True:
        name = ask("카테고리: ", v.parse_category_name)
        if name in service.categories.names():
            return name
        print_error(f"등록되지 않은 카테고리입니다: '{name}'")
        if input(f"'{name}'을(를) 새로 등록할까요? (y/N): ").strip().lower() == "y":
            service.add_category(name)
            print(f"[저장 완료] category={name}")
            return name


def ask_details(service: BudgetService) -> dict[str, Any]:
    """거래와 반복 내역이 공통으로 쓰는 입력 항목."""
    return {
        "type": ask("타입(income/expense): ", v.parse_type),
        "category": ask_category(service),
        "amount": ask("금액(양수): ", v.parse_amount),
        "memo": ask("메모(선택): ", v.parse_memo),
        "tags": ask("태그(쉼표로 구분, 없으면 엔터): ", v.parse_tags),
    }


# ---------- 명령별 처리 함수 ----------
@log_call
@measure_time
def cmd_add(args: Args, service: BudgetService) -> None:
    date = ask("날짜(YYYY-MM-DD): ", v.parse_date)
    tx = service.add_transaction(date=date, **ask_details(service))
    print(f"[저장 완료] id={tx.id}")


@log_call
@measure_time
def cmd_list(args: Args, service: BudgetService) -> None:
    items = service.latest(args.limit)
    print(fmt.transactions_table(items) if items else "등록된 거래가 없습니다.")


@log_call
@measure_time
def cmd_search(args: Args, service: BudgetService) -> None:
    items = service.search(
        SearchFilter(
            date_from=args.date_from,
            date_to=args.date_to,
            category=args.category,
            type=args.type,
            keyword=args.q,
            tag=args.tag,
        )
    )
    if items:
        print(fmt.transactions_table(items))
        print(f"\n총 {len(items)}건")
    else:
        print("조건에 맞는 거래가 없습니다.")


@log_call
@measure_time
def cmd_summary(args: Args, service: BudgetService) -> None:
    print(fmt.summary_text(service.summarize(args.month, args.top)))


@log_call
@measure_time
def cmd_update(args: Args, service: BudgetService) -> None:
    fields = ("date", "type", "category", "amount", "memo", "tags")
    changes = {f: getattr(args, f) for f in fields if getattr(args, f) is not None}
    if not changes:
        raise UsageError(
            "수정할 항목이 없습니다.", "예: update --id TX-000001 --amount 20000 --memo 저녁"
        )
    tx = service.update_transaction(args.id, changes)
    print(f"[수정 완료] id={tx.id}")
    print(fmt.transactions_table([tx]))


@log_call
@measure_time
def cmd_delete(args: Args, service: BudgetService) -> None:
    service.delete_transaction(args.id)
    print(f"[삭제 완료] id={args.id}")


@log_call
@measure_time
def cmd_budget_set(args: Args, service: BudgetService) -> None:
    service.budgets.set(args.month, args.amount)
    print(f"[저장 완료] {args.month} 예산 {fmt.won(args.amount)}")


@log_call
@measure_time
def cmd_budget_list(args: Args, service: BudgetService) -> None:
    budgets = service.budgets.all()
    if not budgets:
        print("설정된 예산이 없습니다.")
    for month, amount in sorted(budgets.items()):
        print(f"- {month}: {fmt.won(amount)}")


@log_call
@measure_time
def cmd_category_add(args: Args, service: BudgetService) -> None:
    name = args.name or ask("카테고리명: ", v.parse_category_name)
    service.add_category(name)
    print(f"[저장 완료] category={name}")


@log_call
@measure_time
def cmd_category_list(args: Args, service: BudgetService) -> None:
    for name in service.categories.names():
        print(f"- {name}")


@log_call
@measure_time
def cmd_category_remove(args: Args, service: BudgetService) -> None:
    name = args.name or ask("삭제할 카테고리명: ", v.parse_category_name)
    service.remove_category(name)
    print(f"[삭제 완료] category={name}")


@log_call
@measure_time
def cmd_import(args: Args, service: BudgetService) -> None:
    report = service.import_csv(args.csv_path, args.strict)
    print(f"[완료] imported={report.imported}, skipped={len(report.skipped)}")
    for reason in report.skipped:
        print(f"  - 건너뜀 {reason}")
    if report.report_path:
        print(f"[리포트] {report.report_path}")


@log_call
@measure_time
def cmd_export(args: Args, service: BudgetService) -> None:
    if not (args.month or args.date_from or args.date_to):
        raise UsageError(
            "내보낼 기간이 없습니다.",
            "--month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 를 붙여 주세요.",
        )
    condition = SearchFilter(date_from=args.date_from, date_to=args.date_to, month=args.month)
    count = service.export_csv(args.out, condition)
    print(f"[완료] {args.out} ({count} records)")


@log_call
@measure_time
def cmd_backup(args: Args, service: BudgetService) -> None:
    print(f"[백업 완료] {service.backup()}")


@log_call
@measure_time
def cmd_recurring_add(args: Args, service: BudgetService) -> None:
    day = ask("매달 며칠(1~31): ", v.parse_day)
    rule = service.add_recurring(day=day, **ask_details(service))
    print(f"[저장 완료] id={rule.id}")


@log_call
@measure_time
def cmd_recurring_list(args: Args, service: BudgetService) -> None:
    rules = service.recurring.all()
    print(fmt.recurring_table(rules) if rules else "등록된 반복 내역이 없습니다.")


@log_call
@measure_time
def cmd_recurring_remove(args: Args, service: BudgetService) -> None:
    service.remove_recurring(args.id)
    print(f"[삭제 완료] id={args.id}")


@log_call
@measure_time
def cmd_recurring_apply(args: Args, service: BudgetService) -> None:
    created, skipped = service.apply_recurring(args.month)
    print(f"[완료] {args.month} 생성={len(created)}, 이미 있어서 건너뜀={skipped}")
    if created:
        print(fmt.transactions_table(created))


# ---------- 명령어 정의 ----------
class KoreanParser(argparse.ArgumentParser):
    """argparse의 영어 오류를 '원인 + 힌트' 형식의 한국어로 바꾼다."""

    def error(self, message: str) -> NoReturn:
        rules = (
            (r"the following arguments are required: (.+)", r"필수 항목이 빠졌습니다: \1"),
            (r"unrecognized arguments: (.+)", r"알 수 없는 옵션입니다: \1"),
            (r"argument (.+): expected one argument", r"\1 뒤에 값이 필요합니다."),
            (r"argument .+: invalid choice: ('.*?').*", r"없는 명령입니다: \1"),
        )
        for pattern, korean in rules:
            message = re.sub(pattern, korean, message)
        raise UsageError(message, f"사용 방법: {self.prog} --help")


def build_parser() -> KoreanParser:
    # 모든 명령이 함께 쓰는 옵션. 명령어 앞과 뒤 어디에 써도 된다.
    common = KoreanParser(add_help=False)
    common.add_argument(
        "--data-dir",
        type=Path,
        default=argparse.SUPPRESS,
        metavar="폴더",
        help="저장 폴더 (기본값: ./data)",
    )

    parser = KoreanParser(
        prog="python -m budget_app",
        description="나만의 용돈 기입장",
        parents=[common],
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", metavar="명령")

    def command(
        group: Any, name: str, help_text: str, handler: Callable[[Args, BudgetService], None]
    ) -> argparse.ArgumentParser:
        sub: argparse.ArgumentParser = group.add_parser(
            name, help=help_text, description=help_text, parents=[common], allow_abbrev=False
        )
        sub.set_defaults(handler=handler)
        return sub

    def command_group(name: str, help_text: str) -> Any:
        sub = commands.add_parser(
            name, help=help_text, description=help_text, parents=[common], allow_abbrev=False
        )
        return sub.add_subparsers(dest="action", required=True, metavar="동작")

    def add_period(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--from", dest="date_from", type=v.parse_date, metavar="YYYY-MM-DD", help="시작일")
        sub.add_argument("--to", dest="date_to", type=v.parse_date, metavar="YYYY-MM-DD", help="종료일")

    command(commands, "add", "거래 추가 (대화형 입력)", cmd_add)

    sub = command(commands, "list", "거래 목록 (최신순)", cmd_list)
    sub.add_argument("--limit", type=v.parse_count, default=10, metavar="N", help="보여 줄 개수 (기본값: 10)")

    sub = command(commands, "search", "거래 검색 (최신순)", cmd_search)
    add_period(sub)
    sub.add_argument("--category", metavar="이름", help="카테고리")
    sub.add_argument("--type", type=v.parse_type, metavar="income|expense", help="타입")
    sub.add_argument("--q", metavar="키워드", help="메모에 들어 있는 글자")
    sub.add_argument("--tag", metavar="태그", help="태그")

    sub = command(commands, "summary", "월별 요약", cmd_summary)
    sub.add_argument("--month", type=v.parse_month, required=True, metavar="YYYY-MM", help="요약할 월")
    sub.add_argument("--top", type=v.parse_count, default=5, metavar="N", help="지출 TOP 개수 (기본값: 5)")

    sub = command(commands, "update", "거래 수정 (옵션 방식)", cmd_update)
    sub.add_argument("--id", type=str.upper, required=True, metavar="ID", help="수정할 거래 id")
    sub.add_argument("--date", type=v.parse_date, metavar="YYYY-MM-DD", help="새 날짜")
    sub.add_argument("--type", type=v.parse_type, metavar="income|expense", help="새 타입")
    sub.add_argument("--category", metavar="이름", help="새 카테고리")
    sub.add_argument("--amount", type=v.parse_amount, metavar="금액", help="새 금액")
    sub.add_argument("--memo", type=v.parse_memo, metavar="메모", help='새 메모 (지우려면 "")')
    sub.add_argument("--tags", type=v.parse_tags, metavar="태그,태그", help='새 태그 (지우려면 "")')

    sub = command(commands, "delete", "거래 삭제", cmd_delete)
    sub.add_argument("--id", type=str.upper, required=True, metavar="ID", help="삭제할 거래 id")

    budget = command_group("budget", "예산 설정/조회")
    sub = command(budget, "set", "월 예산 설정", cmd_budget_set)
    sub.add_argument("--month", type=v.parse_month, required=True, metavar="YYYY-MM", help="예산 월")
    sub.add_argument("--amount", type=v.parse_amount, required=True, metavar="금액", help="예산 금액")
    command(budget, "list", "예산 목록", cmd_budget_list)

    category = command_group("category", "카테고리 관리")
    sub = command(category, "add", "카테고리 추가", cmd_category_add)
    sub.add_argument("--name", type=v.parse_category_name, metavar="이름", help="없으면 물어봅니다")
    command(category, "list", "카테고리 목록", cmd_category_list)
    sub = command(category, "remove", "카테고리 삭제 (사용 중이면 막음)", cmd_category_remove)
    sub.add_argument("--name", type=v.parse_category_name, metavar="이름", help="없으면 물어봅니다")

    sub = command(commands, "import", "CSV 가져오기", cmd_import)
    sub.add_argument("--from", dest="csv_path", type=Path, required=True, metavar="CSV", help="가져올 파일")
    sub.add_argument("--strict", action="store_true", help="잘못된 행이 하나라도 있으면 전체 취소")

    sub = command(commands, "export", "CSV 내보내기 (기간 필수)", cmd_export)
    sub.add_argument("--out", type=Path, required=True, metavar="CSV", help="저장할 파일")
    sub.add_argument("--month", type=v.parse_month, metavar="YYYY-MM", help="내보낼 월")
    add_period(sub)

    command(commands, "backup", "백업 파일 만들기", cmd_backup)

    recurring = command_group("recurring", "반복 내역 관리")
    command(recurring, "add", "반복 내역 등록 (대화형 입력)", cmd_recurring_add)
    command(recurring, "list", "반복 내역 목록", cmd_recurring_list)
    sub = command(recurring, "remove", "반복 내역 삭제", cmd_recurring_remove)
    sub.add_argument("--id", type=str.upper, required=True, metavar="ID", help="삭제할 반복 내역 id")
    sub = command(recurring, "apply", "특정 월에 거래 자동 생성", cmd_recurring_apply)
    sub.add_argument("--month", type=v.parse_month, required=True, metavar="YYYY-MM", help="생성할 월")
    return parser


# ---------- 시작점 ----------
def setup_logging(data_dir: Path) -> None:
    logging.basicConfig(
        filename=data_dir / "app.log",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


@handle_errors
def main(argv: Sequence[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")  # 표시 못 하는 글자 때문에 멈추지 않게 한다

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return

    data_dir: Path = getattr(args, "data_dir", Path("data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(data_dir)
    service = BudgetService(data_dir)
    if service.initialize():
        print(f"[안내] 저장 파일을 준비했습니다: {data_dir}")
    args.handler(args, service)
