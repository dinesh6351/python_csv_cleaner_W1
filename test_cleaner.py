import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parent


class CleanerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.output = self.directory / "cleaned.json"

    def run_cleaner(self, source: Path, destination: Path | None = None):
        return subprocess.run(
            [sys.executable, str(PROJECT / "cleaner.py"), str(source),
             str(destination if destination is not None else self.output)],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def sample(self, csv_text: str) -> Path:
        source = self.directory / "input.csv"
        source.write_text(csv_text, encoding="utf-8")
        return source

    def read_output(self):
        return json.loads(self.output.read_text(encoding="utf-8"))

    def test_customer_sample_preserves_order_unicode_and_quoted_comma(self):
        result = self.run_cleaner(PROJECT / "data" / "customers.csv")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Kept 3, skipped 3", result.stderr)
        self.assertEqual(result.stderr.count("WARNING Skipped row"), 3)
        self.assertNotIn("invalid-email", result.stderr)
        self.assertNotIn("@example.com", result.stderr)
        self.assertEqual(self.read_output(), [
            {"customer_id": "001", "name": "Asha", "email": "asha@example.com"},
            {"customer_id": "003", "name": "Dev, Kumar", "email": "dev@example.com"},
            {"customer_id": "005", "name": "மீரா", "email": "meera@example.com"},
        ])

    def test_three_bad_input_files(self):
        cases = [
            ("bad_values.csv", ["103"], 3),
            ("bad_width.csv", ["203"], 2),
            ("duplicate_ids.csv", ["301", "0301"], 2),
        ]
        for filename, expected_ids, skipped in cases:
            with self.subTest(filename=filename):
                result = self.run_cleaner(PROJECT / "data" / filename)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr.count("WARNING Skipped row"), skipped)
                self.assertEqual([row["customer_id"] for row in self.read_output()], expected_ids)

    def test_header_only_produces_empty_array(self):
        result = self.run_cleaner(self.sample("customer_id,name,email\n"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_output(), [])

    def test_all_invalid_rows_produce_empty_array(self):
        result = self.run_cleaner(self.sample("customer_id,name,email\n1,Asha,bad\n"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Kept 0, skipped 1", result.stderr)
        self.assertEqual(self.read_output(), [])

    def test_invalid_header_fails_without_output(self):
        result = self.run_cleaner(self.sample("customer_id,name,phone\n"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("CSV header must contain", result.stderr)
        self.assertFalse(self.output.exists())

    def test_broken_csv_preserves_prior_output(self):
        self.output.write_bytes(b"[]\n")
        source = self.sample('customer_id,name,email\n1,Asha,asha@example.com\n2,"open\n')
        result = self.run_cleaner(source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Could not finish", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.output.read_bytes(), b"[]\n")

    def test_missing_input_fails_without_output(self):
        result = self.run_cleaner(self.directory / "missing.csv")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Could not finish", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.output.exists())

    def test_same_path_does_not_replace_source(self):
        source = self.sample("customer_id,name,email\n1,Asha,asha@example.com\n")
        before = source.read_bytes()
        result = self.run_cleaner(source, source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("input and output must be different files", result.stderr)
        self.assertEqual(source.read_bytes(), before)

    def test_missing_output_folder_fails_without_traceback(self):
        destination = self.directory / "missing" / "output.json"
        result = self.run_cleaner(PROJECT / "data" / "customers.csv", destination)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Could not finish", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
