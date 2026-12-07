import asyncio
import unittest
from unittest.mock import Mock
from transports.framing import Receiver, frames
from transports.outbound import OutboundQueue
from transports.bluez_gatt import Characteristic, COMMAND


def decode(packets):
    receiver = Receiver()
    for packet in packets:
        message = receiver.accept(packet)
    return message


class FramingTests(unittest.TestCase):
    def test_negotiated_frames_reduce_count_and_preserve_unicode(self):
        message = {'text': 'Temperatura e posição °C ' * 100}
        legacy, large = frames(message, 1), frames(message, 2, 244)
        self.assertLess(len(large), len(legacy) / 10)
        self.assertTrue(all(len(packet) <= 244 for packet in large))
        self.assertEqual(decode(large), message)
        self.assertEqual(decode(legacy), message)


class OutboundTests(unittest.IsolatedAsyncioTestCase):
    async def test_latest_readings_merge_without_losing_other_modules(self):
        queue = OutboundQueue(128)
        queue.put_nowait(frames({'type': 'sensor.readings', 'partial': False, 'readings': [{'address': 3, 'value': 20}, {'address': 8, 'value': False}]}, 1))
        queue.put_nowait(frames({'type': 'sensor.readings', 'partial': True, 'readings': [{'address': 3, 'value': 25}]}, 2))
        self.assertEqual(queue.qsize(), 1)
        readings = decode(await queue.get())
        self.assertFalse(readings['partial'])
        self.assertEqual(readings['readings'], [{'address': 3, 'value': 25}, {'address': 8, 'value': False}])

    async def test_latest_info_merges_and_remains_bounded(self):
        queue = OutboundQueue(128)
        queue.put_nowait(frames({'type': 'device.changed', 'info': {'network': 'wifi'}}, 1))
        for index in range(100):
            queue.put_nowait(frames({'type': 'device.changed', 'info': {'metrics': {'cpu': index}}}, index + 2))
        self.assertEqual(queue.qsize(), 1)
        self.assertEqual(decode(await queue.get())['info'], {'network': 'wifi', 'metrics': {'cpu': 99}})

    async def test_critical_event_precedes_data_and_telemetry(self):
        queue = OutboundQueue(128)
        for index, kind in enumerate(('device.changed', 'execution.data', 'execution.failed')):
            queue.put_nowait(frames({'type': kind}, index))
        self.assertEqual([decode(await queue.get())['type'] for _ in range(3)], ['execution.failed', 'execution.data', 'device.changed'])

    async def test_response_interrupts_telemetry_between_frames(self):
        session = Mock(generation=0, multiplex=True)
        session.receiver = Receiver()
        session.telemetry_paused = Mock(return_value=False)
        command = Characteristic(COMMAND, ['write'], session)
        command.events = Mock(notifying=True)
        command.policy.secured = True
        seen, first = [], asyncio.Event()
        def emit(values):
            seen.append(values['Value'])
            first.set()
        command.events.emit_properties_changed = emit
        telemetry = frames({'type': 'device.changed', 'info': {'large': 'x' * 500}}, 1)
        reply = frames({'type': 'ok'}, 2)
        task = asyncio.create_task(command.notify(telemetry, telemetry=True))
        await asyncio.wait_for(first.wait(), 1)
        command.processing_command = True
        await command.notify(reply)
        command.processing_command = False
        await asyncio.wait_for(task, 2)
        transfers = [int.from_bytes(packet[1:3], 'big') for packet in seen]
        first_reply = transfers.index(2)
        self.assertEqual(transfers[first_reply:first_reply + len(reply)], [2] * len(reply))
        self.assertIn(1, transfers[first_reply + len(reply):])

    async def test_disconnect_prevents_stale_fragments(self):
        session = Mock(generation=0, multiplex=True)
        session.receiver = Receiver()
        session.telemetry_paused = Mock(return_value=False)
        command = Characteristic(COMMAND, ['write'], session)
        command.events = Mock(notifying=True)
        command.policy.secured = True
        def disconnect(values):
            session.generation += 1
        command.events.emit_properties_changed.side_effect = disconnect
        await command.notify(frames({'data': 'x' * 100}, 1))
        self.assertEqual(command.events.emit_properties_changed.call_count, 1)

    async def test_mtu_limits_writes_to_the_negotiated_value(self):
        from dbus_next import Variant, DBusError
        session = Mock(generation=0, multiplex=True)
        command = Characteristic(COMMAND, ['write'], session)
        command.events = Mock(notifying=True)
        options = {'device': Variant('o', '/peer/one'), 'mtu': Variant('q', 247)}
        command.WriteValue(bytes(244), options)
        self.assertEqual(session.frame_bytes, 244)
        with self.assertRaises(DBusError):
            command.WriteValue(bytes(245), options)
        with self.assertRaises(DBusError):
            command.WriteValue(bytes(21), {'device': Variant('o', '/peer/one')})

    async def test_critical_event_passes_during_a_transfer_window(self):
        session = Mock(generation=0, multiplex=True)
        session.receiver = Receiver()
        session.events = OutboundQueue(128)
        session.telemetry_paused = Mock(return_value=True)
        command = Characteristic(COMMAND, ['write'], session)
        command.events = Mock(notifying=True)
        command.policy.secured = True
        done = asyncio.Event()
        def emit(values):
            if values['Value'][2] == 2:
                done.set()
        command.events.emit_properties_changed = emit
        session.events.put_nowait(frames({'type': 'execution.completed'}, 2))
        task = asyncio.create_task(command.notify(frames({'type': 'device.changed'}, 1), telemetry=True))
        try:
            await asyncio.wait_for(done.wait(), 1)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
