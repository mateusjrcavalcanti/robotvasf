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
            def move_steps(self, address, steps):
                result = super().move_steps(address, steps)
                self._stepper_energized[address] = True
                return result
        for fail in (False, True):
            with self.subTest(fail=fail):
                modules = StickyModules()
                executor = Executor(WebDisplay(), modules)
                operations = [{"operation": "stepper.move", "address": 1, "value": 5}]
                if fail:
                    operations.append({"operation": "system.wait", "seconds": -1})
                identifier = executor.upload(Program.model_validate({"version": 1, "operations": operations}))
                if fail:
                    with self.assertRaises(ValueError):
                        executor.start(identifier)
                else:
                    executor.start(identifier)
                self.assertFalse(modules.readings(1)["stepper_energized"])

    def test_upload_rejects_capability_and_channel_mismatch(self):
        executor = Executor(WebDisplay(), SimulatedModules())
        for operation in (
            {"operation": "servo.position", "address": 3, "value": 90},
            {"operation": "display.show_text", "text": {"operation": "module.read", "address": 8, "sensor": "infrared", "channel": 1}},
        ):
            with self.assertRaises(ValueError):
                executor.upload(Program.model_validate({"version": 1, "operations": [operation]}))
