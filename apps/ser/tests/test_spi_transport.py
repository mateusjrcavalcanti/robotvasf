import tempfile
import threading
import unittest
from unittest.mock import patch

from adapters.contracts import ModuleUnavailable
from adapters.raspberry_pi.spi_codec import encode, decode
from adapters.raspberry_pi.spi_modules import SpiModules
from adapters.raspberry_pi.spi_priority import SpiPriority
from runtime.timing import Timings


class SpiTransportTests(unittest.TestCase):
    def adapter(self, owner, fail_first=False):
        adapter = SpiModules.__new__(SpiModules)
        adapter._lock = SpiPriority()
        adapter._bus_owner = owner
        adapter._sequence = 0
        adapter._session = 123
        adapter.speed_hz = 10000
        adapter.timings=Timings()
        adapter._last_seen={}
        adapter.transport_metrics = {'transactions': 0, 'retries': 0, 'failures': 0, 'last_ms': 0}
        class Device:
            requests = []
            replies = 0
            max_speed_hz = 0
            def xfer2(self, data):
                if bytes(data[:2]) == b'\xa5\x5a':
                    self.requests.append(bytes(data))
                    return [0] * len(data)
                self.replies += 1
                request = self.requests[-1]
                reply = bytearray(encode(request[3], request[4], b'\0', response=True,
                                         sequence=int.from_bytes(request[5:7], 'big'), session=int.from_bytes(request[7:11], 'big')))
                if fail_first and self.replies == 1:
                    reply[-1] ^= 1
                self.assert_length = len(data)
                return list(reply)
        adapter._spi = Device()
        return adapter

    def test_absent_address_probe_is_separate_from_failures_of_active_communication(self):
        from unittest.mock import Mock
        with tempfile.TemporaryFile() as owner, patch('adapters.raspberry_pi.spi_modules.time.sleep'):
            adapter=self.adapter(owner); adapter._scanner=threading.current_thread(); adapter._present={}
            adapter._spi.xfer2=Mock(side_effect=OSError('Sem resposta'))
            with self.assertRaises(OSError): adapter.transfer(3,254)
            self.assertEqual(adapter.transport_metrics['probe_absent'],1)
            self.assertEqual(adapter.transport_metrics['probe_retries'],1)
            self.assertEqual(adapter.transport_metrics['failures'],0)
            self.assertEqual(adapter.transport_metrics['retries'],0)

    def test_retry_preserves_transaction_identity_even_for_motor_command(self):
        with tempfile.TemporaryFile() as owner, patch('adapters.raspberry_pi.spi_modules.time.sleep'):
            adapter = self.adapter(owner, fail_first=True)
            self.assertEqual(adapter.transfer(16, 110, (160).to_bytes(4, 'big')), b'\0')
            self.assertEqual(len(adapter._spi.requests), 2)
            self.assertEqual(adapter._spi.requests[0], adapter._spi.requests[1])
            self.assertEqual(adapter.transport_metrics['retries'], 1)
            adapter.transfer(16, 110, (160).to_bytes(4, 'big'))
            self.assertNotEqual(adapter._spi.requests[1], adapter._spi.requests[2])

    def test_ir_transaction_clocks_only_14_request_and_15_response_bytes(self):
        with tempfile.TemporaryFile() as owner, patch('adapters.raspberry_pi.spi_modules.time.sleep') as sleep:
            adapter = self.adapter(owner)
            adapter.transfer(8, 100)
            self.assertEqual(len(adapter._spi.requests[0]), 14)
            self.assertEqual(adapter._spi.assert_length, 15)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [.0015, .003])

    def test_stale_session_or_sequence_is_rejected_even_with_valid_crc(self):
        frame = encode(8, 100, b'\1', session=20, sequence=2, response=True)
        self.assertEqual(decode(frame, 8, 100, session=20, sequence=2), b'\1')
        for session, sequence in ((19, 2), (20, 1)):
            with self.assertRaises(ModuleUnavailable):
                decode(frame, 8, 100, session=session, sequence=sequence)

    def test_crc_detects_each_single_bit_corruption(self):
        original = encode(3, 100, bytes(range(17)), response=True)
        for byte in range(len(original)):
            for bit in range(8):
                frame = bytearray(original)
                frame[byte] ^= 1 << bit
                with self.assertRaises(ModuleUnavailable):
                    decode(frame, 3, 100)
