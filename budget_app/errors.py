"""프로그램에서 쓰는 오류 종류. 모두 '원인 + 해결 힌트'를 함께 가진다."""


class AppError(Exception):
    """사용자에게 보여 줄 수 있는 오류의 부모 클래스."""

    exit_code = 1

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class UsageError(AppError):
    """명령어나 옵션을 잘못 입력한 경우."""

    exit_code = 2


class ValidationError(AppError):
    """날짜, 금액 등 입력값이 잘못된 경우."""


class NotFoundError(AppError):
    """찾는 데이터가 없는 경우."""


class DataFileError(AppError):
    """저장 파일이나 CSV 파일의 내용이 잘못된 경우."""
