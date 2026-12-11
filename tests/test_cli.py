"""CLI smoke tests for jsonschema-lite."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschemalite.cli import main


def _write(directory, name, data):
    path = Path(directory) / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


class TestCliValidate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.schema = _write(self.tmp.name, "schema.json",
                             {"type": "object",
                              "properties": {"name": {"type": "string"}},
                              "required": ["name"]})
        self.valid = _write(self.tmp.name, "valid.json", {"name": "Ada"})
        self.invalid = _write(self.tmp.name, "invalid.json", {"name": 1})

    def tearDown(self):
        self.tmp.cleanup()

    def test_validate_valid_exit_0(self):
        self.assertEqual(main(["validate", self.schema, self.valid]), 0)

    def test_validate_invalid_exit_1(self):
        self.assertEqual(main(["validate", self.schema, self.invalid]), 1)

    def test_validate_json_report(self):
        import io
        from contextlib import redirect_stdout
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["validate", self.schema, self.invalid, "--json"])
        self.assertEqual(code, 1)
        report = json.loads(buffer.getvalue())
        self.assertFalse(report["valid"])
        self.assertEqual(len(report["errors"]), 1)
        self.assertEqual(report["errors"][0]["path"], "/name")
        self.assertEqual(report["errors"][0]["keyword"], "type")

    def test_validate_json_report_valid(self):
        import io
        from contextlib import redirect_stdout
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["validate", self.schema, self.valid, "--json"])
        self.assertEqual(code, 0)
        report = json.loads(buffer.getvalue())
        self.assertTrue(report["valid"])
        self.assertEqual(report["errors"], [])

    def test_missing_file_exit_2(self):
        self.assertEqual(
            main(["validate", self.schema, "/nonexistent/x.json"]), 2)

    def test_module_entry_point(self):
        result = subprocess.run(
            [sys.executable, "-m", "jsonschemalite", "validate",
             self.schema, self.valid],
            capture_output=True, text=True, cwd=Path(__file__).parent.parent)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "Valid")


class TestCliCheckSchema(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_schema_valid(self):
        path = _write(self.tmp.name, "s.json", {"type": "string"})
        self.assertEqual(main(["check-schema", path]), 0)

    def test_check_schema_invalid(self):
        path = _write(self.tmp.name, "s.json", {"type": "str",
                                                "required": "name"})
        self.assertEqual(main(["check-schema", path]), 1)


if __name__ == "__main__":
    unittest.main()
