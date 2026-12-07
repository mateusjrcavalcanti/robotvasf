from pathlib import Path
import tempfile
import unittest

from runtime.core_ipc import CoreStateService
from runtime.ipc import UnixClient


class CoreStateIpcTests(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_and_replay_for_ui(self):
        state = {"execution": {"status": "idle"}, "display": {"revision": 1},
                 "metrics": {"cpu": 10}}
        with tempfile.TemporaryDirectory() as directory:
            service = await CoreStateService(Path(directory) / "core.sock", lambda: dict(state)).open()
            client = UnixClient("core", service.ipc.path)
            try:
                first = await client.call("state.snapshot")
                self.assertEqual(first["state"]["execution"]["status"], "idle")
                state["metrics"] = {"cpu": 20}
                same = await client.call("state.snapshot")
                self.assertEqual(same["event_id"], first["event_id"])
                self.assertEqual(same["state"]["metrics"]["cpu"], 20)
                state["execution"] = {"status": "running", "id": 7}
                changed = await client.call("state.snapshot")
                self.assertGreater(changed["event_id"], same["event_id"])
                replay = await client.call("events.since", {"event_id": first["event_id"],
                                                             "generation": first["generation"]})
                self.assertEqual(replay["events"][-1]["body"]["execution"]["id"], 7)
            finally:
                await service.close()

    async def test_display_snapshot_does_not_wait_for_slow_device_inventory(self):
        import asyncio
        import threading
        entered, release = threading.Event(), threading.Event()
        def full_state():
            entered.set()
            release.wait(3)
            return {'execution': {'status': 'idle'}, 'modules': []}
        view = {'execution': {'status': 'running'}, 'display': {'revision': 42, 'text': 'Presença: Esquerda'}}
        with tempfile.TemporaryDirectory() as directory:
            service = await CoreStateService(Path(directory) / 'core.sock', full_state, lambda: dict(view)).open()
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                client = UnixClient('core', service.ipc.path)
                snapshot = await asyncio.wait_for(client.call('display.snapshot'), .5)
                self.assertEqual(snapshot['state'], view)
                self.assertNotIn('modules', snapshot['state'])
                self.assertFalse(release.is_set())
            finally:
                release.set()
                await service.close()

    async def test_visual_revision_wakes_wait_without_polling_devices(self):
        import asyncio
        from runtime.timing import RevisionSignal,Timings
        signal=RevisionSignal(); timing=Timings()
        state={'execution':{'status':'running'},'display':{'revision':0}}
        with tempfile.TemporaryDirectory() as directory:
            service=await CoreStateService(Path(directory)/'core.sock',lambda:state,lambda:state,signal,timing).open()
            client=UnixClient('core',service.ipc.path)
            try:
                first=await client.call('display.wait',{'after':-1})
                waiting=asyncio.create_task(client.call('display.wait',{'after':first['view_revision'],'generation':first['generation']}))
                await asyncio.sleep(.03); self.assertFalse(waiting.done())
                state['display']={'revision':1}; signal.notify()
                second=await asyncio.wait_for(waiting,.25)
                self.assertEqual(second['state']['display']['revision'],1)
                self.assertGreater(second['view_revision'],first['view_revision'])
                await client.call('display.presented',{'milliseconds':12.5})
                self.assertEqual(timing.snapshot()['display.notify_to_present']['mean_ms'],12.5)
            finally: await service.close()


if __name__ == "__main__":
    unittest.main()
