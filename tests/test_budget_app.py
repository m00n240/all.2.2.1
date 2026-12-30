"""자동 검증. 실행: python3 -m unittest -v"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from budget_app.errors import AppError
from budget_app.models import SearchFilter
from budget_app.services import BudgetService

ROOT = Path(__file__).resolve().parent.parent
HEADER = "date,type,category,amount,memo,tags\n"
GOOD = "2026-12-01,expense,식비,10000,점심,배달\n"
BAD = "2026-13-40,expense,식비,10000,없는 날짜,\n"


class BudgetAppTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.data = self.dir / "data"

    def run_app(self, *args: str, typed: str = "") -> subprocess.CompletedProcess[str]:
        """실제 사용처럼 매번 새 프로세스로 프로그램을 실행한다."""
        command = [sys.executable, "-X", "utf8", "-m", "budget_app", *args]
        return subprocess.run(
            [*command, "--data-dir", str(self.data)],
            input=typed, capture_output=True, encoding="utf-8", cwd=ROOT,
        )

    def service(self) -> BudgetService:
        self.data.mkdir(exist_ok=True)
        service = BudgetService(self.data)
        service.initialize()
        return service

    def csv(self, text: str) -> Path:
        path = self.dir / "in.csv"
        path.write_text(HEADER + text, encoding="utf-8")
        return path

    def test_data_survives_restart(self) -> None:
        """프로그램을 껐다 켜도 거래, 카테고리, 예산이 남아 있다."""
        self.run_app("add", typed="2026-12-01\nexpense\n식비\n10000\n점심\n배달\n")
        self.run_app("category", "add", "--name", "여행")
        self.run_app("budget", "set", "--month", "2026-12", "--amount", "350000")
        self.assertIn("TX-000001", self.run_app("list").stdout)
        self.assertIn("여행", self.run_app("category", "list").stdout)
        self.assertIn("350,000원", self.run_app("budget", "list").stdout)

    def test_import_partial_success(self) -> None:
        """기본 import는 올바른 행만 저장하고 리포트를 남긴다."""
        report = self.service().import_csv(self.csv(GOOD + BAD + GOOD))
        self.assertEqual((report.imported, len(report.skipped)), (2, 1))
        self.assertIn("3번째 줄", (self.data / "import_report.txt").read_text("utf-8"))

    def test_import_strict_rolls_back(self) -> None:
        """--strict는 잘못된 행이 하나라도 있으면 한 건도 저장하지 않는다."""
        service = self.service()
        service.import_csv(self.csv(GOOD))
        before = service.transactions.file.path.read_bytes()
        with self.assertRaises(AppError):
            service.import_csv(self.csv(GOOD + BAD), strict=True)
        self.assertEqual(service.transactions.file.path.read_bytes(), before)

    def test_original_kept_when_replace_fails(self) -> None:
        """삭제 도중 멈춰도 원본이 남고 임시 파일은 지워진다."""
        service = self.service()
        service.import_csv(self.csv(GOOD))
        before = service.transactions.file.path.read_bytes()
        with mock.patch("budget_app.storage.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                service.delete_transaction("TX-000001")
        self.assertEqual(service.transactions.file.path.read_bytes(), before)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def test_export_then_import_keeps_values(self) -> None:
        """내보낸 CSV를 그대로 다시 가져올 수 있다."""
        service = self.service()
        service.import_csv(self.csv(GOOD))
        out = self.dir / "out.csv"
        service.export_csv(out, SearchFilter(month="2026-12"))
        self.assertEqual(out.read_text("utf-8").splitlines()[0], HEADER.strip())
        self.assertEqual(service.import_csv(out).imported, 1)

    def test_used_category_cannot_be_removed(self) -> None:
        self.service().import_csv(self.csv(GOOD))
        result = self.run_app("category", "remove", "--name", "식비")
        self.assertEqual(result.returncode, 1)
        self.assertIn("삭제할 수 없습니다", result.stderr)

    def test_error_has_hint_and_exit_code(self) -> None:
        """오류는 스택트레이스 없이 원인과 힌트로 나오고 종료 코드는 0이 아니다."""
        result = self.run_app("summary", "--month", "2026-13")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[힌트]", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
