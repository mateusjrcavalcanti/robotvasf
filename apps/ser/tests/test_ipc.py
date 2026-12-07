import asyncio
import os
from pathlib import Path
import tempfile
import unittest

from runtime.ipc import StateJournal, UnixClient, UnixService, encode_frame, read_frame


class IpcTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_are_bounded_idempotent_and_generation_checked(self):
        calls = []

        async def increment(request):
            calls.append(request.body["amount"])
            await asyncio.sleep(.01)
            return {"total": sum(calls)}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ser.sock"
            service = await UnixService("runner", path, {"counter.add": increment}).start()
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with self.assertRaisesRegex(RuntimeError, "já está ativo"):
                await UnixService("runner", path, {}).start()
            client = UnixClient("runner", path)
            try:
                first, repeated = await asyncio.gather(
                    client.call("counter.add", {"amount": 2}, request_id="same"),
                    client.call("counter.add", {"amount": 2}, request_id="same"))
                self.assertEqual(first, repeated)
                self.assertEqual(calls, [2])
                with self.assertRaisesRegex(ValueError, "reutilizado"):
                    await client.call("counter.add", {"amount": 3}, request_id="same")
                self.assertEqual(await client.call("counter.add", {"amount": 3}), {"total": 5})
                client.generation = "old"
                with self.assertRaisesRegex(ValueError, "reiniciado"):
                    await client.call("counter.add", {"amount": 5})
                self.assertEqual(client.generation, service.generation)
                self.assertEqual(calls, [2, 3])
            finally:
                await service.close()
            self.assertFalse(path.exists())

    async def test_deadline_and_frame_limits(self):
        async def slow(_request):
            await asyncio.sleep(.2)
            return {"late": True}

        with tempfile.TemporaryDirectory() as directory:
            service = await UnixService("runner", Path(directory) / "ser.sock", {"slow": slow}).start()
            try:
                client = UnixClient("runner", service.path)
                with self.assertRaisesRegex(ValueError, "Prazo"):
                    await client.call("slow", deadline_ms=50)
            finally:
                await service.close()
        with self.assertRaisesRegex(ValueError, "64 KiB"):
            encode_frame({"text": "x" * 65536})

    def test_snapshot_and_replay_after_gap_or_restart(self):
        journal = StateJournal("boot-1")
        first = journal.publish("execution.started", {"id": 4}, state={"execution": {"id": 4}})
        journal.publish("display.changed", {"revision": 2}, state={"display": {"revision": 2}})
        self.assertEqual([event["event_id"] for event in journal.since(first["event_id"], "boot-1")["events"]], [2])
        self.assertEqual(journal.since(0, "boot-2")["snapshot"]["execution"]["id"], 4)
        for index in range(300):
            journal.publish("telemetry", {"sample": index})
        self.assertEqual(journal.since(1, "boot-1")["event_id"], 302)
        self.assertIsNotNone(journal.since(1, "boot-1")["snapshot"])


if __name__ == "__main__":
    unittest.main()
