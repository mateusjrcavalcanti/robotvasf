import unittest
from runtime.event_state import Transition, Samples
from runtime.program import Program


class EventStateTests(unittest.TestCase):
    def test_module_work_requires_notification_or_settled_deadline(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from runtime.module_events import ModuleEvents
        queue=[]
        events=object.__new__(ModuleEvents)
        events.adapter=SimpleNamespace(has_event=lambda token:bool(queue))
        events.entries={0:{'tokens':[('token',8)],'settling':False}}
        transition=Transition('change',stable_seconds=.15)
        self.assertFalse(events.ready(0,transition))
        queue.append('event')
        self.assertTrue(events.ready(0,transition))
        self.assertEqual(queue,['event'])
        queue.clear()
        events.entries[0]['settling']=True
        transition.since=10
        with patch('runtime.module_events.time.monotonic',return_value=10.1):
            self.assertFalse(events.ready(0,transition))
        with patch('runtime.module_events.time.monotonic',return_value=10.2):
            self.assertTrue(events.ready(0,transition))

    def test_edges_and_rearming(self):
        event = Transition(stable_seconds=.05)
        self.assertFalse(event.observe(False, 0))
        self.assertFalse(event.observe(False, .1))
        self.assertFalse(event.observe(True, .2))
        self.assertTrue(event.observe(True, .3))
        self.assertFalse(event.observe(True, .4))
        event.observe(False, .5)
        event.observe(False, .6)
        event.observe(True, .7)
        self.assertTrue(event.observe(True, .8))

    def test_change_compares_last_published_value(self):
        event = Transition('change', tolerance=2, stable_seconds=0, initial=False)
        self.assertFalse(event.observe(10, 0))
        self.assertFalse(event.observe(11, 1))
        self.assertTrue(event.observe(12, 2))
        self.assertFalse(event.observe(13, 3))

    def test_shared_sample_is_acquired_once(self):
        count = []
        samples = Samples()
        def read():
            count.append(1)
            return 7
        self.assertEqual(samples.read('a', read), 7)
        self.assertEqual(samples.read('a', read), 7)
        self.assertEqual(len(count), 1)

    def test_periodic_rejects_busy_loop(self):
        with self.assertRaises(ValueError):
            Program.model_validate({'version': 1, 'events': [{'event': 'periodic', 'interval': 0}]})

class EventExecutionTests(unittest.TestCase):
    def test_periodic_has_no_overlap_and_stops(self):
        import threading
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        executor = Executor(WebDisplay())
        program = Program.model_validate({'version': 1, 'variables': ['ticks'], 'events': [
            {'event': 'start', 'body': [{'operation': 'variable.set', 'name': 'ticks', 'value': 0}]},
            {'event': 'periodic', 'interval': .05, 'initial': False, 'body': [
                {'operation': 'variable.change', 'name': 'ticks', 'value': 1}]},
            {'event': 'timer', 'seconds': .18, 'body': [{'operation': 'system.stop'}]},
        ]})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertGreaterEqual(executor.variable('ticks'), 2)
        self.assertLessEqual(executor.variable('ticks'), 4)

    def test_ir_pair_has_single_combined_state_and_requirements(self):
        from adapters.simulated.modules import SimulatedModules
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import EventSource
        modules = SimulatedModules()
        executor = Executor(WebDisplay(), modules)
        program = Program.model_validate({'version': 1, 'events': [{
            'event': 'change', 'condition': {'operation': 'event.source', 'resource': 'ir_pair', 'address': 8, 'right_address': 9}}]})
        self.assertEqual(executor.requirements(program), {8: {'infravermelho'}, 9: {'infravermelho'}})
        self.assertIn(executor.value(EventSource(operation='event.source', resource='ir_pair', address=8, right_address=9)),
                      ('esquerda', 'direita', 'ambos', 'nenhum'))

class NumericDebounceTests(unittest.TestCase):
    def test_continuously_changing_value_stabilizes_threshold_not_exact_sample(self):
        event = Transition('change', tolerance=2, stable_seconds=.1, initial=False)
        event.observe(10, 0); event.observe(10, .11)
        self.assertFalse(event.observe(13, .2))
        self.assertTrue(event.observe(14, .31))
        self.assertFalse(event.observe(14.5, .5))

class OccurrenceTests(unittest.TestCase):
    def test_captured_value_survives_new_sensor_reading(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import NativeReading
        from runtime import context
        from runtime.native import NativeDevices
        from adapters.simulated.imu import SimulatedImu
        imu = SimulatedImu()
        context.configure(None, WebDisplay(), NativeDevices(imu, None, None))
        executor = Executor(WebDisplay())
        live = NativeReading(operation='native.read', sensor='roll_deg')
        executor._locals.capture = {}
        self.assertEqual(executor.value(live), 0)
        executor._locals.occurrence = dict(executor._locals.capture)
        imu.configure({'roll_deg': 25})
        captured = live.model_copy(update={'sample_source': 'event'})
        self.assertEqual(executor.value(captured), 0)

class CooperativeEventTests(unittest.TestCase):
    def test_waiting_forever_handlers_do_not_starve_stop_timer(self):
        import threading
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        executor = Executor(WebDisplay())
        events = [{'event': 'start', 'body': [{'operation': 'control.forever', 'body': [
            {'operation': 'system.wait', 'seconds': 30}]}]} for _ in range(5)]
        events.append({'event': 'timer', 'seconds': .1, 'body': [{'operation': 'system.stop'}]})
        program = Program.model_validate({'version': 1, 'events': events})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(executor.status()['status'], 'cancelled')

class DisplayEventTests(unittest.TestCase):
    def test_clear_one_text_preserves_other_slots(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import ClearDisplay
        display = WebDisplay()
        display.show_text('left', 'one', 'top_left')
        display.show_text('right', 'two', 'top_right')
        executor = Executor(display)
        executor.run([ClearDisplay(operation='display.clear', scope='text', key='one')])
        self.assertEqual(set(display.texts), {'two'})
        revision = display.revision
        display.show_text('right', 'two', 'top_right')
        self.assertEqual(display.revision, revision)

class CooperativeProcedureTests(unittest.TestCase):
    def test_waiting_procedures_do_not_starve_timer_and_keep_local_parameters(self):
        import threading
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        executor = Executor(WebDisplay())
        program = Program.model_validate({'version': 1, 'procedures': [{
            'name': 'sleep', 'parameters': ['delay'], 'body': [
                {'operation': 'system.wait', 'seconds': {'operation': 'variable.get', 'name': 'delay'}}]}],
            'events': [{'event': 'start', 'body': [{'operation': 'procedure.call', 'name': 'sleep', 'arguments': [30]}]} for _ in range(5)] + [
                {'event': 'timer', 'seconds': .1, 'body': [{'operation': 'system.stop'}]}]})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(executor.status()['status'], 'cancelled')

class CooperativeReturnTests(unittest.TestCase):
    def test_waiting_return_procedures_do_not_starve_timer(self):
        import threading
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        executor = Executor(WebDisplay())
        program = Program.model_validate({'version': 1, 'procedures': [{
            'name': 'number', 'parameters': [], 'returns': True, 'return_value': 42,
            'body': [{'operation': 'system.wait', 'seconds': 30}]}],
            'events': [{'event': 'start', 'body': [{'operation': 'display.show_text', 'text': {
                'operation': 'procedure.value', 'name': 'number', 'arguments': []}}]} for _ in range(5)] + [
                {'event': 'timer', 'seconds': .1, 'body': [{'operation': 'system.stop'}]}]})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(executor.status()['status'], 'cancelled')

class ActuatorQueueTests(unittest.TestCase):
    def test_waiting_commands_for_one_motor_do_not_occupy_all_workers(self):
        import threading
        from adapters.simulated.modules import SimulatedModules
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        modules = SimulatedModules()
        calls = []
        def move(address, steps, **kwargs):
            calls.append((address, steps))
            modules.cancel.wait(2)
            if modules.cancel.is_set():
                raise ValueError('Execução interrompida')
        modules.move_steps = move
        display = WebDisplay()
        executor = Executor(display, modules)
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'start', 'body': [{'operation': 'stepper.move', 'address': 16, 'value': 1}]} for _ in range(5)
        ] + [
            {'event': 'timer', 'seconds': .08, 'body': [{'operation': 'display.show_text', 'text': 'alive'}]},
            {'event': 'timer', 'seconds': .2, 'body': [{'operation': 'system.stop'}]},
        ]})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(display.text, 'alive')
        self.assertEqual(len(calls), 1)

class FailurePolicyTests(unittest.TestCase):
    def test_failure_is_terminal_without_handler_blocks(self):
        import threading
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        executor = Executor(WebDisplay())
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'start', 'body': [{'operation': 'system.wait', 'seconds': -1}]},
            {'event': 'start', 'body': [{'operation': 'system.wait', 'seconds': 30}]},
        ]})
        identifier = executor.upload(program)
        errors = []
        def run():
            try:
                executor.start(identifier)
            except ValueError as error:
                errors.append(str(error))
        worker = threading.Thread(target=run, daemon=True)
        worker.start(); worker.join(2)
        self.assertEqual(len(errors), 1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(executor.status()['status'], 'failed')
        self.assertTrue(executor.status()['error'])

    def test_failure_event_option_is_rejected(self):
        from runtime.program import EventSource
        with self.assertRaises(ValueError):
            EventSource(operation='event.source', resource='servo', address=32, state='failed')

class LatestPresenceTests(unittest.TestCase):
    def test_presence_changes_while_busy_deliver_the_latest_snapshot(self):
        import threading
        import time
        from adapters.simulated.modules import SimulatedModules
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        modules = SimulatedModules()
        modules.configure(8, {'infrared': [False]})
        modules.configure(9, {'infrared': [False]})
        executor = Executor(WebDisplay(), modules)
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'change', 'stable_seconds': 0, 'interval': .05,
             'condition': {'operation': 'event.source', 'resource': 'ir_pair', 'address': 8, 'right_address': 9},
             'body': [{'operation': 'system.wait', 'seconds': .4},
                      {'operation': 'data.publish', 'channel': 'left', 'value': {'operation': 'module.read', 'sensor': 'infrared', 'address': 8, 'sample_source': 'event'}},
                      {'operation': 'data.publish', 'channel': 'right', 'value': {'operation': 'module.read', 'sensor': 'infrared', 'address': 9, 'sample_source': 'event'}}]},
            {'event': 'timer', 'seconds': 1.2, 'body': [{'operation': 'system.stop'}]},
        ]})
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),), daemon=True)
        worker.start()
        time.sleep(.12); modules.configure(8, {'infrared': [True]})
        time.sleep(.08); modules.configure(9, {'infrared': [True]})
        worker.join(3)
        self.assertFalse(worker.is_alive())
        outputs = executor.data.drain()
        self.assertEqual([(item['channel'], item['value']) for item in outputs[-2:]], [('left', True), ('right', True)])
        self.assertGreater(executor._event_metrics.get('presence_coalesced', 0), 0)

class CancellationRaceTests(unittest.TestCase):
    def test_completed_cancelled_task_does_not_turn_stop_into_failure(self):
        from runtime.executor import Executor
        from runtime.event_scheduler import EventScheduler
        from runtime.native.display import WebDisplay
        from runtime.program import ProgramEvent
        executor = Executor(WebDisplay())
        class FinishingTask:
            def advance(self, pool, now, resources):
                executor.stop()
                raise ValueError('Execução interrompida (bloco example)')
        scheduler = EventScheduler(executor, [ProgramEvent(event='start')])
        scheduler.jobs[0] = FinishingTask()
        scheduler.run()
        self.assertTrue(executor._stop.is_set())

    def test_real_failure_is_not_hidden_by_a_simultaneous_stop(self):
        from runtime.executor import Executor
        from runtime.event_scheduler import EventScheduler
        from runtime.native.display import WebDisplay
        from runtime.program import ProgramEvent
        executor = Executor(WebDisplay())
        class FailingTask:
            def advance(self, pool, now, resources):
                executor.stop()
                raise ValueError('Leitura inválida')
        scheduler = EventScheduler(executor, [ProgramEvent(event='start')])
        scheduler.jobs[0] = FailingTask()
        with self.assertRaisesRegex(ValueError, 'Leitura inválida'):
            scheduler.run()


class SampleFreshnessTests(unittest.TestCase):
    def test_slow_acquisition_is_fresh_from_completion(self):
        from unittest.mock import patch
        clock = [0.0]
        calls = []
        def acquire():
            calls.append(1)
            clock[0] += .2
            return {"temperature_c": 23.5, "humidity_percent": 58}
        samples = Samples()
        with patch('runtime.event_state.time.monotonic', side_effect=lambda: clock[0]):
            first = samples.read(('module', 3), acquire)
            second = samples.read(('module', 3), acquire)
            self.assertEqual(first['temperature_c'], 23.5)
            self.assertEqual(second['humidity_percent'], 58)
            self.assertEqual(len(calls), 1)
            clock[0] += .06
            samples.read(('module', 3), acquire)
            self.assertEqual(len(calls), 2)

    def test_environmental_fields_share_one_device_acquisition(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import SensorReading
        class Modules:
            calls = 0
            def readings(self, address):
                self.calls += 1
                return {"temperature_c": 23.5, "humidity_percent": 58, "light_percent": 65}
        modules = Modules()
        executor = Executor(WebDisplay(), modules)
        results = [executor.value(SensorReading(operation='module.read', address=3, sensor=name))
                   for name in ('temperature_c', 'humidity_percent', 'light_percent')]
        self.assertEqual(results, [23.5, 58, 65])
        self.assertEqual(modules.calls, 1)
