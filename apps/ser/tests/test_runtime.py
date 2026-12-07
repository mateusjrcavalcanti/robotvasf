import asyncio
import binascii
import struct
import threading
import time
import unittest

from runtime.native.display import WebDisplay
from runtime.executor import Executor, Program
from adapters.simulated.modules import SimulatedModules
from adapters.raspberry_pi.spi_modules import decode, encode
from transports.framing import Receiver, frames
from transports.session import SerSession
from transports.pairing import pairing


class RuntimeTests(unittest.TestCase):
    def test_pin_authorization_and_replayed_start_execute_once(self):
        async def verify():
            executor = Executor(WebDisplay())
            session = SerSession(executor, SimulatedModules())
            async def command(identifier, kind, payload):
                receiver = Receiver()
                result = None
                for packet in frames({"version": 1, "id": identifier, "type": kind, "payload": payload}, identifier):
                    for response in await session.write(packet):
                        result = receiver.accept(response)
                return result
            try:
                self.assertTrue((await command(1, "hello", {}))["requires_authorization"])
                self.assertEqual((await command(2, "authorize", {"pin": "wrong"}))["type"], "error")
                self.assertEqual((await command(3, "authorize", {"pin": pairing.status()["pin"]}))["type"], "authorized")
                accepted = await command(4, "program.upload", {"version": 1, "operations": [
                    {"operation": "display.show_text", "text": "RobotVASF"},
                ]})
                payload = {"program_id": accepted["program_id"]}
                self.assertEqual((await command(5, "program.start", payload))["type"], "program.started")
                await session.execution
                self.assertEqual((await command(5, "program.start", payload))["type"], "program.started")
                self.assertEqual(executor.status()["id"], 1)
            finally:
                await session.close()
        asyncio.run(verify())

    def test_spi_envelope_matches_firmware_layout(self):
        frame = encode(16, 110, struct.pack(">i", -32), response=True)
        self.assertEqual(frame[:5], b"\x5a\xa5\x04\x10\x6e")
        self.assertEqual(frame[12:16], struct.pack(">i", -32))
        self.assertEqual(int.from_bytes(frame[-2:], "big"), binascii.crc_hqx(frame[:-2], 0xffff))
        self.assertEqual(decode(frame, 16, 110), struct.pack(">i", -32))
        corrupt = bytearray(frame)
        corrupt[3] ^= 1
        with self.assertRaises(LookupError):
            decode(bytes(corrupt), 16, 110)

    def test_framing_unicode_and_missing_fragment(self):
        message = {"version": 1, "id": 7, "text": "RobotVASF 🌱" * 8}
        packets = frames(message, 7)
        receiver = Receiver()
        result = None
        for packet in packets:
            self.assertLessEqual(len(packet), 20)
            result = receiver.accept(packet)
        self.assertEqual(result, message)
        receiver.accept(packets[0])
        with self.assertRaises(ValueError):
            receiver.accept(packets[2])

    def test_modules_and_executor_share_adapter(self):
        modules = SimulatedModules()
        display = WebDisplay()
        executor = Executor(display, modules)
        program = Program.model_validate({"version": 1, "operations": [
            {"operation": "servo.position", "address": 32, "value": 90},
            {"operation": "stepper.move", "address": 16, "value": -32},
            {"operation": "stepper.stop", "address": 16},
            {"operation": "display.show_text", "text": {
                "operation": "module.read", "address": 3, "sensor": "temperature_c",
            }},
        ]})
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "23.5")
        self.assertEqual(modules.readings(32)["servo_degrees"], 90)
        state = modules.readings(16)
        self.assertEqual(state["step_position"], -32)
        self.assertFalse(state["stepper_energized"])

    def test_stop_interrupts_wait_and_keeps_cancelled_state(self):
        executor = Executor(WebDisplay())
        identifier = executor.upload(Program.model_validate({
            "version": 1, "operations": [{"operation": "system.wait", "seconds": 30.0}],
        }))
        errors = []
        def run():
            try:
                executor.start(identifier)
            except ValueError as error:
                errors.append(str(error))
        worker = threading.Thread(target=run)
        worker.start()
        for _ in range(50):
            if executor.status()["status"] == "running":
                break
            time.sleep(.01)
        executor.stop()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)
        self.assertEqual(executor.status()["status"], "cancelled")
        self.assertIsNone(executor.status()["error"])

    def test_repeat_and_condition_read_the_sensor_through_adapter(self):
        modules = SimulatedModules()
        display = WebDisplay()
        executor = Executor(display, modules)
        program = Program.model_validate({
            "version": 1, "operations": [{
                "operation": "control.repeat", "times": 2,
                "body": [{
                    "operation": "control.if",
                    "condition": {"operation": "operator", "function": "GT", "values": [
                        {"operation": "module.read", "address": 3, "sensor": "temperature_c"}, 20,
                    ]},
                    "body": [{"operation": "display.show_text", "text": "Quente"}],
                    "otherwise": [{"operation": "display.clear"}],
                }],
            }],
        })
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "Quente")

    def test_session_rejects_commands_before_hello(self):
        async def verify():
            session = SerSession(Executor(WebDisplay()), SimulatedModules())
            response = []
            for packet in frames({"version": 1, "id": 1, "type": "modules.list", "payload": {}}, 1):
                response.extend(await session.write(packet))
            receiver = Receiver()
            result = None
            for packet in response:
                result = receiver.accept(packet)
            self.assertEqual(result["type"], "error")
            self.assertEqual(result["reply_to"], 1)
        asyncio.run(verify())

    def test_module_removal_cancels_program_during_wait(self):
        modules = SimulatedModules()
        executor = Executor(WebDisplay(), modules)
        identifier = executor.upload(Program.model_validate({
            "version": 1, "operations": [
                {"operation": "system.wait", "seconds": 5.0},
                {"operation": "display.show_text", "text": {
                    "operation": "module.read", "address": 3, "sensor": "temperature_c",
                }},
            ],
        }))
        errors = []
        def run():
            try:
                executor.start(identifier)
            except ValueError as error:
                errors.append(str(error))
        worker = threading.Thread(target=run)
        worker.start()
        for _ in range(50):
            if executor.status()["status"] == "running":
                break
            time.sleep(.01)
        modules.set_present(3, False)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertIn("Módulos ausentes", errors[0])
