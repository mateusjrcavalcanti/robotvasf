import threading
import time
import unittest
from unittest.mock import patch

from runtime.event_state import Samples
from adapters.raspberry_pi.spi_priority import SpiPriority


class AcquisitionTests(unittest.TestCase):
    def test_slow_sensor_does_not_block_another_source(self):
        samples = Samples()
        entered, release, fast_done = threading.Event(), threading.Event(), threading.Event()
        def slow():
            entered.set()
            release.wait(2)
            return 10
        first = threading.Thread(target=lambda: samples.read('slow', slow))
        second = threading.Thread(target=lambda: (samples.read('fast', lambda: 20), fast_done.set()))
        first.start()
        self.assertTrue(entered.wait(1))
        second.start()
        try:
            self.assertTrue(fast_done.wait(.3), 'Outro sensor ficou bloqueado pela aquisição lenta')
        finally:
            release.set()
            first.join(2)
            second.join(2)

    def test_slow_sensor_does_not_block_display_or_stop_timer(self):
        from adapters.simulated.modules import SimulatedModules
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        shown, entered, release = threading.Event(), threading.Event(), threading.Event()
        errors = []
        class Modules(SimulatedModules):
            def readings(self, address):
                entered.set()
                release.wait(2)
                return super().readings(address)
        class Display(WebDisplay):
            def show_text(self, *args, **kwargs):
                super().show_text(*args, **kwargs)
                shown.set()
        executor = Executor(Display(), Modules())
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'start', 'body': [{'operation': 'display.show_text', 'text': 'Pronto'}]},
            {'event': 'change', 'condition': {'operation': 'module.read', 'address': 3, 'sensor': 'temperature_c'}, 'body': []},
            {'event': 'timer', 'seconds': .1, 'body': [{'operation': 'system.stop'}]},
        ]})
        def run():
            try:
                executor.start(executor.upload(program))
            except Exception as error:
                errors.append(str(error))
        worker = threading.Thread(target=run)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(shown.wait(.3), 'A leitura do sensor bloqueou a tela')
            self.assertTrue(executor._stop.wait(.3), 'A leitura do sensor bloqueou o temporizador')
        finally:
            release.set()
            executor.stop()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])

    def test_presence_updates_display_while_environmental_read_is_blocked(self):
        from adapters.simulated.modules import SimulatedModules
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        entered, release, initial, detected = (threading.Event() for _ in range(4))
        errors = []
        class Modules(SimulatedModules):
            def readings(self, address):
                if address == 3:
                    entered.set()
                    release.wait(3)
                return super().readings(address)
        class Display(WebDisplay):
            def show_text(self, text, *args, **kwargs):
                super().show_text(text, *args, **kwargs)
                (detected if text == 'True' else initial).set()
        modules = Modules()
        executor = Executor(Display(), modules)
        reading = {'operation': 'module.read', 'address': 8, 'sensor': 'infrared'}
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'change', 'stable_seconds': 0, 'interval': .05, 'condition': reading,
             'body': [{'operation': 'display.show_text', 'text': {**reading, 'sample_source': 'event'}}]},
            {'event': 'change', 'condition': {'operation': 'module.read', 'address': 3, 'sensor': 'temperature_c'}, 'body': []},
        ]})
        def run():
            try:
                executor.start(executor.upload(program))
            except Exception as error:
                errors.append(str(error))
        worker = threading.Thread(target=run)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(initial.wait(.5))
            modules.configure(8, {'infrared': [True]})
            self.assertTrue(detected.wait(.4), 'A presença ficou esperando o sensor ambiental')
            self.assertFalse(release.is_set())
        finally:
            release.set()
            executor.stop()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])


class BusPriorityTests(unittest.TestCase):
    def test_presence_overtakes_queued_discovery(self):
        self.assertEqual(self.order(False), ['presence', 'discovery'])

    def test_aged_discovery_is_not_starved(self):
        self.assertEqual(self.order(True), ['discovery', 'presence'])

    def order(self, age):
        from contextlib import nullcontext
        real_clock = time.monotonic
        bus, result = SpiPriority(), []
        clock = [0.0]
        def queued(count):
            deadline = real_clock() + 1
            while real_clock() < deadline:
                with bus._condition:
                    if len(bus._waiting) == count:
                        return
                time.sleep(.001)
            self.fail('Requisição não entrou na fila')
        def use(priority, label):
            with bus.hold(priority):
                result.append(label)
        control = patch('adapters.raspberry_pi.spi_priority.time.monotonic', side_effect=lambda: clock[0]) if age else nullcontext()
        with control:
            with bus.hold(0):
                low = threading.Thread(target=use, args=(3, 'discovery'))
                low.start()
                queued(1)
                if age:
                    clock[0] = 2
                high = threading.Thread(target=use, args=(0, 'presence'))
                high.start()
                queued(2)
            low.join(2)
            high.join(2)
        self.assertFalse(low.is_alive() or high.is_alive())
        return result
