import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest

from runtime.executor import Executor
from runtime.native.display import WebDisplay
from runtime.program import Program
from runtime.runner_ipc import RunnerClient, RunnerService


class RunnerIpcTests(unittest.IsolatedAsyncioTestCase):
    async def test_program_input_output_and_replay_across_ipc(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runner.sock"
            service = await RunnerService(Executor(WebDisplay()), path).open()
            client = RunnerClient(path)
            try:
                program = Program.model_validate({"version": 1, "operations": [
                    {"operation": "system.wait", "seconds": .05},
                    {"operation": "data.publish", "channel": "saida", "value": {
                        "operation": "data.read", "channel": "entrada", "default": 0}},
                ]})
                program_id = await client.upload(program)
                execution_id = await client.start(program_id, request_id="run-once")
                self.assertEqual(await client.start(program_id, request_id="run-once"), execution_id)
                await client.input(execution_id, "entrada", "number", 42)
                for _ in range(50):
                    status = await client.status()
                    if status["execution"]["status"] != "running":
                        break
                    await asyncio.sleep(.01)
                self.assertEqual(status["execution"]["status"], "completed")
                self.assertEqual((await client.outputs())[0]["value"], 42)
                snapshot = await client.events_since()
                self.assertEqual(snapshot["snapshot"]["execution"]["id"], execution_id)
                replay = await client.events_since(1, snapshot["generation"])
                self.assertTrue(any(item["kind"] == "execution.completed" for item in replay["events"]))
                with self.assertRaisesRegex(ValueError, "não está ativa"):
                    await client.input(execution_id, "entrada", "number", 43)
            finally:
                await service.close()

    async def test_runner_is_a_separate_process_in_simulation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runner.sock"
            environment = {**os.environ, "ROBOTVASF_SER_MODE": "simulation",
                           "ROBOTVASF_SER_ASSETS": str(Path(directory) / "assets")}
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "runtime.runner_service", str(path), env=environment,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                # Startup imports the real schema and services; wait for readiness,
                # allowing CPU contention during the full suite.
                deadline = asyncio.get_running_loop().time() + 10
                while asyncio.get_running_loop().time() < deadline:
                    if path.exists():
                        break
                    if process.returncode is not None:
                        raise AssertionError((await process.communicate())[1].decode())
                    await asyncio.sleep(.02)
                self.assertTrue(path.exists(), "Runner não abriu o socket")
                client = RunnerClient(path)
                program_id = await client.upload(Program.model_validate({"version": 1, "operations": [
                    {"operation": "display.show_text", "text": "Processo separado"}]}))
                execution_id = await client.start(program_id)
                for _ in range(100):
                    status = await client.status()
                    if status["execution"]["status"] != "running":
                        break
                    await asyncio.sleep(.02)
                self.assertEqual(status["execution"]["status"], "completed")
                self.assertEqual(status["execution"]["id"], execution_id)
                self.assertEqual(status["display"]["text"], "Processo separado")
            finally:
                process.terminate()
                await asyncio.wait_for(process.communicate(), timeout=5)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
