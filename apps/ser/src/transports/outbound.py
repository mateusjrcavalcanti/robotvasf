"""Bounded outbound messages: reliable events first, latest telemetry per topic."""
import asyncio
from transports.framing import frames

TELEMETRY = {'modules', 'orientation.changed', 'sensor.readings', 'device.changed'}
CRITICAL = {'execution.completed', 'execution.cancelled', 'execution.failed', 'protocol.error'}


def topic(packets):
    message = getattr(packets, 'message', {})
    return message.get('type') if message.get('reply_to') is None and message.get('type') in TELEMETRY else None


def priority(packets):
    message = getattr(packets, 'message', {})
    if message.get('type') in CRITICAL:
        return 0
    return 2 if topic(packets) else 1


class OutboundQueue(asyncio.Queue):
    def _put(self, packets):
        key = topic(packets)
        previous = next((item for item in self._queue if key and topic(item) == key), None)
        if previous is not None:
            message = dict(packets.message)
            if key == 'device.changed':
                message['info'] = {**previous.message.get('info', {}), **message.get('info', {})}
            elif key == 'sensor.readings' and message.get('partial'):
                readings = {item['address']: item for item in previous.message.get('readings', [])}
                readings.update({item['address']: item for item in message.get('readings', [])})
                message['readings'] = list(readings.values())
                message['partial'] = previous.message.get('partial', False)
            packets = frames(message, packets.transfer, packets.frame_bytes)
            self._queue.remove(previous)
            self._unfinished_tasks -= 1
        super()._put(packets)

    def _get(self):
        best = min(self._queue, key=priority)
        self._queue.remove(best)
        return best

    def get_reliable_nowait(self):
        if not self._queue:
            return None
        best = min(self._queue, key=priority)
        if priority(best) >= 2:
            return None
        self._queue.remove(best)
        self._wakeup_next(self._putters)
        return best
