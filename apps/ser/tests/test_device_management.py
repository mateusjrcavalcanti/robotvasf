import asyncio
import unittest
from unittest.mock import patch

from adapters.simulated.connectivity import SimulatedConnectivity
from adapters.simulated.modules import SimulatedModules
from runtime.device_settings import DeviceSettings
from runtime.executor import Executor
from runtime.native.display import WebDisplay
from transports.framing import Receiver, frames
from transports.pairing import pairing
from transports.session import SerSession


class DeviceManagementTests(unittest.TestCase):
    def test_simulated_settings_validation(self):
        settings = DeviceSettings(simulation=True)
        self.assertEqual(settings.set_name('meu-ser')['name'], 'RobotVASF - meu-ser')
        self.assertEqual(settings.set_volume(7)['volume'], 7)
        with self.assertRaises(ValueError):
            settings.set_name('Nome inválido')
        with self.assertRaises(ValueError):
            settings.set_volume(101)

    def test_authorized_info_and_sensor_flow(self):
        async def check():
            async def immediate(function, *args, **kwargs):
                return function(*args, **kwargs)
            class Native:
                def orientation(self):
                    return {
                        'roll_deg': 1.5, 'pitch_deg': -2.5,
                        'acceleration_m_s2': [0.1, 0.2, 9.8],
                        'gyroscope_deg_s': [1.0, 2.0, 3.0],
                    }

                def capture(self):
                    return {'samples': 96000, 'peak': 120, 'sample_rate': 48000, 'seconds': 2.0}

            session = SerSession(Executor(WebDisplay()), SimulatedModules(), SimulatedConnectivity(), Native())
            async def command(identifier, kind, payload=None):
                receiver = Receiver()
                result = None
                for packet in frames({'version': 1, 'id': identifier, 'type': kind, 'payload': payload or {}}, identifier):
                    for answer in await session.write(packet):
                        result = receiver.accept(answer)
                return result
            try:
                self.assertEqual((await command(1, 'device.info'))['type'], 'error')
                hello = await command(2, 'hello')
                self.assertIn('device.audio.capture', hello['commands'])
                self.assertEqual((await command(3, 'authorize', {'pin': pairing.status()['pin']}))['type'], 'authorized')
                with patch('transports.session.settings', DeviceSettings(simulation=True)), patch('transports.session.asyncio.to_thread', immediate):
                    info = await command(4, 'device.info')
                    self.assertEqual(info['settings']['name'], 'RobotVASF - ser')
                    self.assertTrue(info['modules'])
                    self.assertEqual(info['orientation']['gyroscope_deg_s'], [1.0, 2.0, 3.0])
                    self.assertIsNone(info['orientation_error'])
                    capture = await command(5, 'device.audio.capture')
                    self.assertEqual(capture['type'], 'device.audio.capture')
                    self.assertEqual(capture['capture']['samples'], 96000)

                    def orientation_failure():
                        raise OSError('BNO055 indisponível')

                    session.native.orientation = orientation_failure
                    # Let the shared 50 ms acquisition cache expire before injecting the fault.
                    await asyncio.sleep(.06)
                    unavailable = await command(6, 'device.info')
                    self.assertEqual(unavailable['type'], 'device.info')
                    self.assertIsNone(unavailable['orientation'])
                    self.assertEqual(unavailable['orientation_error'], 'BNO055 indisponível')
                    self.assertEqual((await command(7, 'device.name', {'value': 'sala'}))['settings']['hostname'], 'sala')
                    self.assertEqual((await command(8, 'device.volume', {'value': 8}))['settings']['volume'], 8)
                    task = asyncio.create_task(session.monitor())
                    try:
                        for _ in range(50):
                            packets = await asyncio.wait_for(session.events.get(), 3)
                            receiver = Receiver()
                            message = None
                            for packet in packets:
                                message = receiver.accept(packet)
                            if message and message['type'] == 'sensor.readings':
                                self.assertTrue(message['readings'])
                                break
                        else:
                            self.fail('Sem telemetria de sensores')
                    finally:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
            finally:
                await session.close()
        asyncio.run(check())
