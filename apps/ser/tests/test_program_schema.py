import json
import runpy
import unittest
from pathlib import Path

from pydantic import ValidationError

from runtime.program import PROGRAM_VERSION, Program
from runtime.executor import Executor
from runtime.native.display import WebDisplay


class ProgramSchemaTest(unittest.TestCase):
    def test_published_schema_matches_runtime_model(self):
        path = Path(__file__).resolve().parents[1] / "contracts" / f"program-v{PROGRAM_VERSION}.schema.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), Program.model_json_schema())

    def test_generated_types_match_published_schema(self):
        root = Path(__file__).resolve().parents[3]
        schema = json.loads((root / "apps/ser/contracts/program-v1.schema.json").read_text(encoding="utf-8"))
        generate = runpy.run_path(str(root / "apps/ser/scripts/generate_program_types.py"))["schema_types"]
        published = (root / "apps/spw/src/lib/generated/program-v1.ts").read_text(encoding="utf-8")
        self.assertEqual(published, generate(schema))

    def test_version_is_exact_and_boolean_is_rejected(self):
        for invalid in (0, 2, True, "1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                Program.model_validate({"version": invalid, "operations": [{"operation": "display.clear"}]})

    def test_optional_block_ids_and_execution_error(self):
        program = Program.model_validate({"version": 1, "operations": [
            {"operation": "system.wait", "seconds": -1, "block_id": "wait-block"}]})
        executor = Executor(WebDisplay())
        with self.assertRaisesRegex(ValueError, "bloco wait-block"):
            executor.start(executor.upload(program))
        self.assertIn("bloco wait-block", executor.status()["error"])
        with self.assertRaises(ValidationError):
            Program.model_validate({"version": 1, "operations": [
                {"operation": "display.clear", "block_id": "x" * 65}]})

    def test_tree_limits_are_checked_before_execution(self):
        too_many = {"version": 1, "operations": [
            {"operation": "control.repeat", "times": 1,
             "body": [{"operation": "display.clear"} for _ in range(100)]}
            for _ in range(11)]}
        with self.assertRaisesRegex(ValidationError, "1000 operações/valores"):
            Program.model_validate(too_many)
        nested = {"operation": "display.clear"}
        for _ in range(22):
            nested = {"operation": "control.repeat", "times": 1, "body": [nested]}
        with self.assertRaisesRegex(ValidationError, "profundidade"):
            Program.model_validate({"version": 1, "operations": [nested]})


if __name__ == "__main__":
    unittest.main()
