import asyncio
import time
import unittest
from unittest.mock import patch
from adapters.simulated.modules import SimulatedModules
from adapters.simulated.imu import SimulatedImu
from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from adapters.simulated.connectivity import SimulatedConnectivity
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay
from runtime.executor import Executor
from runtime.device_settings import DeviceSettings
from transports.session import SerSession
from transports.framing import Receiver


class LiveStateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.modules = SimulatedModules()
        self.native = NativeDevices(SimulatedImu(), SimulatedAudio(), SimulatedCamera('imx500'))
        self.session = SerSession(Executor(WebDisplay(), self.modules), self.modules, SimulatedConnectivity(), self.native)
        self.session.ready = True
        self.settings = patch('transports.session.settings', DeviceSettings(simulation=True))
        self.settings.start()

    async def asyncTearDown(self):
        self.settings.stop()
        self.session.disconnect()

    def messages(self):
        messages = []
        while not self.session.events.empty():
            receiver = Receiver()
            message = None
            for packet in self.session.events.get_nowait():
                message = receiver.accept(packet)
            if message:
                messages.append(message)
        return messages

    async def drained_poll(self, now):
        messages = []
        # Simulate the transport draining the small bounded telemetry queue.
        for index in range(5):
            await self.session.poll_state(now + index * .01)
            messages.extend(self.messages())
        return messages

    async def test_initial_snapshot_includes_inventory_readings_and_native_availability(self):
        info = await self.session.device_info(include_readings=True)
        self.assertEqual(len(info['modules']), 5)
        self.assertEqual(len(info['readings']), 5)
        self.assertTrue(info['native_devices']['imu']['available'])
        self.assertTrue(info['native_devices']['microphone']['available'])
        self.assertTrue(info['native_devices']['speaker']['available'])
        self.assertIsNone(self.native.audio.last_played)
        self.assertEqual(self.modules._step_positions[16], 0)
        self.assertIsNone(self.modules._servo_positions[32])

    async def test_changes_are_published_without_a_dialog_or_repeated_client_requests(self):
        base = time.monotonic()
        initial = await self.drained_poll(base)
        self.assertIn('sensor.readings', [message['type'] for message in initial])
        self.modules.set_present(8, False)
        self.modules.configure(3, {'temperature_c': 28})
        await asyncio.sleep(.06)
        changed = await self.drained_poll(base + 2.1)
        inventory = next(message['modules'] for message in changed if message['type'] == 'modules')
        self.assertNotIn(8, [item['address'] for item in inventory])
        readings = next(message['readings'] for message in changed if message['type'] == 'sensor.readings')
        self.assertEqual(next(item['values']['temperature_c'] for item in readings if item['address'] == 3), 28)
        self.native.imu.configure({'fault': True})
        await asyncio.sleep(.06)
        updates = await self.drained_poll(base + 4.2)
        error = next(message for message in updates if message['type'] == 'orientation.changed')
        self.assertIsNone(error['orientation'])
        self.assertIn('indisponível', error['orientation_error'])

    async def test_unchanged_readings_are_coalesced_and_have_a_periodic_heartbeat(self):
        base = time.monotonic()
        await self.drained_poll(base)
        await asyncio.sleep(.06)
        updates = await self.drained_poll(base + 2.1)
        self.assertNotIn('sensor.readings', [message['type'] for message in updates])
        updates = await self.drained_poll(base + 8.2)
        self.assertIn('sensor.readings', [message['type'] for message in updates])

    async def test_backpressure_skips_sensor_acquisition_and_disconnect_stops_publication(self):
        for _ in range(24):
            self.session.events.put_nowait([])
        with patch.object(self.modules, 'readings', wraps=self.modules.readings) as acquire:
            await self.session.poll_state()
            acquire.assert_not_called()
        self.assertEqual(self.session.events.qsize(), 24)
        self.session.disconnect()
        await self.session.poll_state()
        self.assertTrue(self.session.events.empty())

    async def test_simultaneous_snapshot_requests_share_collection(self):
        with patch.object(self.session, '_collect_device_info', wraps=self.session._collect_device_info) as collect:
            first, second = await asyncio.gather(self.session.device_info(), self.session.device_info())
            self.assertEqual(first['settings'], second['settings'])
            self.assertEqual(collect.await_count, 1)

    async def test_vision_publishes_mode_changes_without_frame_spam(self):
        caps = {'available': True, 'active_mode': 'objects', 'loading': False, 'installed_modes': ['objects'], 'frame_id': 1}
        base = time.monotonic()
        with patch.object(self.native.camera, 'capabilities', return_value=caps):
            await self.drained_poll(base)
            caps['frame_id'] = 2
            updates = await self.drained_poll(base + 2.1)
            self.assertFalse(any(message.get('info', {}).get('vision') for message in updates))
            caps['loading'] = True
            messages = await self.drained_poll(base + 4.2)
            updates = [message['info']['vision'] for message in messages if message.get('info', {}).get('vision')]
            self.assertTrue(updates[0]['loading'])
            self.assertNotIn('frame_id', updates[0])

    async def test_transfer_window_pauses_acquisition_expires_and_clears_on_disconnect(self):
        from transports.framing import frames
        async def command(identifier, payload):
            receiver = Receiver()
            reply = None
            for packet in frames({'version': 1, 'id': identifier, 'type': 'transport.window', 'payload': payload}, identifier):
                for answer in await self.session.write(packet):
                    reply = receiver.accept(answer)
            return reply
        self.assertEqual((await command(1, {'active': True}))['type'], 'transport.window')
        with patch.object(self.modules, 'readings', wraps=self.modules.readings) as acquire:
            await self.session.poll_state()
            acquire.assert_not_called()
        self.assertTrue(self.session.telemetry_paused())
        self.assertFalse((await command(2, {'active': False}))['active'])
        self.assertFalse(self.session.telemetry_paused())
        await command(3, {'active': True})
        self.session.transfer_until = time.monotonic() - 1
        self.assertFalse(self.session.telemetry_paused())
        await command(4, {'active': True})
        self.session.disconnect()
        self.assertFalse(self.session.telemetry_paused())
