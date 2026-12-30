"""데코레이터: 여러 명령에 공통으로 필요한 기능(예외 처리, 로그, 시간 측정)을 분리한다."""
import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from .errors import AppError

P = ParamSpec("P")  # 원래 함수의 매개변수 타입을 그대로 유지하기 위한 표시
R = TypeVar("R")  # 원래 함수의 반환 타입

logger = logging.getLogger("budget_app")


def print_error(message: str, hint: str = "") -> None:
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, None]) -> Callable[P, int]:
    """오류를 '원인 + 힌트'로 출력하고 종료 코드를 돌려준다(정상 0, 오류는 0이 아님)."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            func(*args, **kwargs)
            return 0
        except AppError as error:
            print_error(error.message, error.hint)
            return error.exit_code
        except (KeyboardInterrupt, EOFError):
            print(file=sys.stderr)
            print_error("입력이 중단되어 저장하지 않았습니다.", "명령을 다시 실행하세요.")
            return 130
        except OSError as error:
            print_error(
                f"파일을 처리할 수 없습니다: {error.filename or ''} ({error.strerror})",
                "파일이 다른 프로그램에서 열려 있는지, 폴더 권한이 있는지 확인하세요.",
            )
            return 1
        except UnicodeDecodeError:
            print_error("저장 파일의 글자가 깨져 있습니다.", "UTF-8로 저장했는지 확인하세요.")
            return 1
        except Exception as error:  # 예상하지 못한 오류도 스택트레이스는 로그에만 남긴다
            logger.exception("예상하지 못한 오류")
            print_error(
                f"예상하지 못한 오류입니다: {type(error).__name__}",
                "저장 폴더의 app.log 를 확인하세요.",
            )
            return 1

    return wrapper


def log_call(func: Callable[P, R]) -> Callable[P, R]:
    """명령의 시작, 완료, 실패를 app.log 에 기록한다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        logger.info("%s 시작", func.__name__)
        try:
            result = func(*args, **kwargs)
        except BaseException as error:
            logger.warning("%s 실패: %s", func.__name__, error or type(error).__name__)
            raise
        logger.info("%s 완료", func.__name__)
        return result

    return wrapper


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """실행 시간을 app.log 에 기록한다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            logger.info("%s 실행 시간: %.3f초", func.__name__, time.perf_counter() - start)

    return wrapper
