import unittest

from runtime.diagnostics import ExecutionHistory, executions
from runtime.executor import Executor, Program
from runtime.native.display import WebDisplay


class ExecutionHistoryTests(unittest.TestCase):
    def setUp(self):
        with executions.lock_entries:
            executions.entries.clear()

    def test_history_is_bounded_and_newest_first(self):
        history = ExecutionHistory(capacity=2)
        history.record("received", program_id=1)
        history.record("started", program_id=1, execution_id=1)
        history.record("completed", program_id=1, execution_id=1, duration_seconds=0.2)

        items = history.snapshot()
        self.assertEqual([item["status"] for item in items], ["completed", "started"])
        self.assertEqual(items[0]["duration_seconds"], 0.2)

    def test_executor_records_received_started_running_and_completed(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "display.show_text", "text": "olá"}],
        })
        program_id = executor.upload(program)
        executor.start(program_id)

        items = [item for item in executions.snapshot() if item.get("program_id") == program_id]
        self.assertEqual([item["status"] for item in items], ["completed", "running", "started", "received"])
        self.assertEqual(items[0]["duration_seconds"] >= 0, True)

    def test_executor_records_failure_with_error(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "system.wait", "seconds": -1}],
        })
        program_id = executor.upload(program)
        with self.assertRaises(ValueError):
            executor.start(program_id)

        items = [item for item in executions.snapshot() if item.get("program_id") == program_id]
        self.assertEqual(items[0]["status"], "failed")
        self.assertIn("Espera", items[0]["error"])


if __name__ == "__main__":
    unittest.main()
