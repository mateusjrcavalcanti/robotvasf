import asyncio
import unittest
import os
from unittest.mock import AsyncMock, patch

from adapters.simulated.modules import SimulatedModules
from runtime.executor import Executor, Program
from runtime.native.display import WebDisplay
from transports.framing import Receiver, frames, FRAGMENT_TIMEOUT, MAX_MESSAGE_BYTES
from transports.session import SerSession
from transports.pairing import pairing


async def command(session, identifier, kind, payload):
    receiver = Receiver()
    result = None
    for packet in frames({"version": 1, "id": identifier, "type": kind, "payload": payload}, identifier):
        for response in await session.write(packet):
            result = receiver.accept(response)
    return result


class ProtocolRegressions(unittest.TestCase):
    def test_large_validation_error_fits_ble_and_session_remains_usable(self):
        async def verify():
            session = SerSession(Executor(WebDisplay()), SimulatedModules())
            try:
                await command(session, 1, "hello", {})
                await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                rejected = await command(session, 3, "program.upload", {
                    "version": 1, "operations": [{"operation": "audio.unknown"}] * 10,
                })
                self.assertEqual(rejected["type"], "error")
                self.assertLessEqual(len(rejected["message"]), 1024)
                reply = await command(session, 4, "program.upload", {
                    "version": 1, "operations": [{"operation": "system.wait", "seconds": .01}],
                })
                self.assertEqual(reply["type"], "program.accepted")
            finally:
                await session.close()
        asyncio.run(verify())

    def test_keepalive_requires_authorization_and_replies_without_device_polling(self):
        async def verify():
            session = SerSession(Executor(WebDisplay()), SimulatedModules())
            session.initial_state = AsyncMock(return_value={})
            try:
                denied = await command(session, 1, "transport.ping", {})
                self.assertEqual(denied["type"], "error")
                hello = await command(session, 2, "hello", {})
                self.assertTrue(hello["transport"]["keepalive"])
                self.assertTrue(hello["transport"]["background_keepalive"])
                await command(session, 3, "authorize", {"pin": pairing.status()["pin"]})
                with patch.object(session, "device_info", new=AsyncMock()) as info:
                    reply = await command(session, 4, "transport.ping", {})
                    self.assertEqual(reply["type"], "transport.pong")
                    reply = await command(session, 5, "transport.ping", {"background": True})
                    self.assertEqual(reply["type"], "transport.pong")
                    self.assertGreater(session.background_until, 0)
                    await command(session, 6, "transport.ping", {"background": False})
                    self.assertEqual(session.background_until, 0)
                    info.assert_not_awaited()
            finally:
                await session.close()
        asyncio.run(verify())

    def test_terminal_event_follows_execution_across_disconnect_and_reauthorization(self):
        async def verify():
            import threading
            executor = Executor(WebDisplay())
            session = SerSession(executor, SimulatedModules())
            session.initial_state = AsyncMock(return_value={})
            entered, release = threading.Event(), threading.Event()
            execute = executor.execute_reserved
            def delayed(execution_id):
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("Test did not release execution")
                return execute(execution_id)
            worker = None
            try:
                with patch.object(executor, "execute_reserved", side_effect=delayed):
                    await command(session, 1, "hello", {})
                    await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                    uploaded = await command(session, 3, "program.upload", {"version": 1, "operations": [{"operation": "system.wait", "seconds": 0}]})
                    started = await command(session, 4, "program.start", {"program_id": uploaded["program_id"]})
                    worker = session.execution
                    self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                    session.disconnect()
                    await command(session, 1, "hello", {})
                    await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                    self.assertEqual(executor.status()["status"], "running")
                    release.set()
                    await worker
                    await session.publish_execution_status()
                    await session.publish_execution_status()
                receiver = Receiver()
                received = []
                while not session.events.empty():
                    for packet in session.events.get_nowait():
                        event = receiver.accept(packet)
                        if event is not None:
                            received.append(event)
                terminal = [event for event in received if event["type"] == "execution.completed"]
                self.assertEqual(len(terminal), 1)
                self.assertEqual(terminal[0]["execution_id"], started["execution_id"])
            finally:
                release.set()
                if worker:
                    await asyncio.gather(worker, return_exceptions=True)
                await session.close()
        asyncio.run(verify())

    def test_new_session_monitor_reports_terminal_state_once_without_starting_the_program(self):
        async def verify(status):
            executor = Executor(WebDisplay())
            session = SerSession(executor, SimulatedModules())
            session.initial_state = AsyncMock(return_value={})
            session.poll_state = AsyncMock()
            worker = None
            state = {"id": 42, "program_id": 7, "status": status,
                     "error": "Falha de teste" if status == "failed" else None}
            try:
                with patch.object(executor, "status", return_value=state):
                    await command(session, 1, "hello", {})
                    await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                    self.assertIsNone(session.execution)
                    worker = asyncio.create_task(session.monitor())
                    packets = await asyncio.wait_for(session.events.get(), .5)
                    receiver = Receiver()
                    for packet in packets:
                        event = receiver.accept(packet)
                    self.assertEqual(event["type"], "execution." + status)
                    self.assertEqual(event["execution_id"], 42)
                    self.assertEqual(event["program_id"], 7)
                    if status == "failed":
                        self.assertEqual(event["message"], "Falha de teste")
                    await session.publish_execution_status()
                    self.assertTrue(session.events.empty())
                    session.disconnect()
                    await session.publish_execution_status()
                    self.assertTrue(session.events.empty())
            finally:
                if worker:
                    worker.cancel()
                    await asyncio.gather(worker, return_exceptions=True)
                await session.close()
        for status in ("completed", "cancelled", "failed"):
            with self.subTest(status=status):
                asyncio.run(verify(status))

    def test_reloaded_spw_can_restart_command_ids_on_same_gatt_session(self):
        async def verify():
            session = SerSession(Executor(WebDisplay()), SimulatedModules())
            try:
                await command(session, 1, "hello", {})
                await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                await command(session, 3, "execution.status", {})
                hello = await command(session, 1, "hello", {})
                self.assertEqual(hello["type"], "hello_ack")
                self.assertFalse(hello["requires_authorization"])
                status = await command(session, 2, "execution.status", {})
                self.assertEqual(status["type"], "execution.status")
            finally:
                await session.close()
        asyncio.run(verify())

    def test_ble_failure_is_visible_and_supervised(self):
        async def verify():
            with patch.dict(os.environ, {"ROBOTVASF_SER_MODE": "simulation", "ROBOTVASF_SER_SPI": "0"}):
                import main
            with patch("transports.bluez_gatt.serve", new=AsyncMock(side_effect=RuntimeError("Rádio removido"))), \
                 patch("logging.Logger.exception"):
                task = asyncio.create_task(main.supervise_ble())
                try:
                    await asyncio.sleep(.02)
                    self.assertEqual(main.health()["status"], "degraded")
                    self.assertEqual(main.ble_state["status"], "failed")
                    self.assertIn("Rádio removido", main.ble_state["error"])
                    self.assertFalse(task.done())
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    main.ble_state.update(status="disabled", error=None)
        asyncio.run(verify())

    def test_fragment_expiration_and_message_limit(self):
        now = [0.0]
        receiver = Receiver(clock=lambda: now[0])
        packets = frames({"text": "RobotVASF" * 10}, 7)
        receiver.accept(packets[0])
        now[0] = FRAGMENT_TIMEOUT
        with self.assertRaisesRegex(ValueError, "expirada"):
            receiver.accept(packets[1])
        self.assertEqual(receiver.parts, [])
        with self.assertRaisesRegex(ValueError, "limite"):
            frames({"text": "x" * MAX_MESSAGE_BYTES}, 1)

    def test_unknown_program_is_rejected_and_terminal_event_has_identifiers(self):
        async def verify():
            session = SerSession(Executor(WebDisplay()), SimulatedModules())
            try:
                hello = await command(session, 1, "hello", {})
                self.assertEqual(hello["limits"]["message_bytes"], MAX_MESSAGE_BYTES)
                self.assertEqual(hello["program_versions"], [1])
                self.assertIn("block_id", hello["program_features"])
                self.assertIn("temporary_audio", hello["program_features"])
                await command(session, 2, "authorize", {"pin": pairing.status()["pin"]})
                rejected = await command(session, 3, "program.start", {"program_id": 999})
                self.assertEqual(rejected["type"], "error")
                self.assertIsNone(session.execution)
                accepted = await command(session, 4, "program.upload", {"version": 1, "operations": [{"operation": "display.show_text", "text": "SER"}]})
                started = await command(session, 5, "program.start", {"program_id": accepted["program_id"]})
                self.assertEqual(started["type"], "program.started")
                self.assertIsInstance(started["execution_id"], int)
                await session.execution
                receiver = Receiver()
                for packet in await session.events.get():
                    terminal = receiver.accept(packet)
                self.assertEqual(terminal["type"], "execution.completed")
                self.assertEqual(terminal["execution_id"], started["execution_id"])
                status = await command(session, 6, "execution.status", {})
                self.assertEqual(status["execution"]["program_id"], accepted["program_id"])
                for identifier in range(7, 138):
                    await command(session, identifier, "execution.status", {})
                expired_replay = await command(session, 5, "program.start", {"program_id": accepted["program_id"]})
                self.assertEqual(expired_replay["type"], "error")
                self.assertEqual(session.executor.status()["id"], started["execution_id"])
            finally:
                await session.close()
        asyncio.run(verify())

    def test_completion_and_failure_apply_stepper_cleanup(self):
        class StickyModules(SimulatedModules):
            def move_steps(self, address, steps, **kwargs):
                result = super().move_steps(address, steps, **kwargs)
                self._stepper_energized[address] = True
                return result
        for fail in (False, True):
            with self.subTest(fail=fail):
                modules = StickyModules()
                executor = Executor(WebDisplay(), modules)
                operations = [{"operation": "stepper.move", "address": 16, "value": 5}]
                if fail:
                    operations.append({"operation": "system.wait", "seconds": -1})
                identifier = executor.upload(Program.model_validate({"version": 1, "operations": operations}))
                if fail:
                    with self.assertRaises(ValueError):
                        executor.start(identifier)
                else:
                    executor.start(identifier)
                self.assertFalse(modules.readings(16)["stepper_energized"])

    def test_upload_rejects_capability_and_channel_mismatch(self):
        executor = Executor(WebDisplay(), SimulatedModules())
        for operation in (
            {"operation": "servo.position", "address": 3, "value": 90},
            {"operation": "display.show_text", "text": {"operation": "module.read", "address": 8, "sensor": "infrared", "channel": 1}},
        ):
            with self.assertRaises(ValueError):
                executor.upload(Program.model_validate({"version": 1, "operations": [operation]}))
