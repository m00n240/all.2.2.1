"""`python -m budget_app` 으로 실행하면 가장 먼저 시작되는 파일."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
