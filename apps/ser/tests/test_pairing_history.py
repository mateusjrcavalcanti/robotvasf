import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from transports.pairing import Pairing


class PairingHistoryTests(unittest.TestCase):
    def test_same_peer_replaces_stale_session_and_pin_has_four_digits(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {
            'ROBOTVASF_SER_ASSETS': str(Path(directory) / 'assets'),
        }):
            pairing = Pairing()
            first = SimpleNamespace(peer='/adapter/dev_AA_BB')
            pairing.request(first)
            self.assertRegex(pairing.pin, r'^\d{4}$')
            pairing.authorize(first, pairing.pin)
            first.disconnect = lambda: pairing.clear(first)
            returning = SimpleNamespace(peer=first.peer)
            pairing.request(returning)
            self.assertIs(pairing.active, returning)
            self.assertIsNone(pairing.pin)

    def test_reconnect_survives_service_restart_but_requires_pin_after_reboot(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {
            'ROBOTVASF_SER_ASSETS': str(Path(directory) / 'assets'),
        }):
            first = Pairing()
            owner = SimpleNamespace(peer='/adapter/dev_AA_BB')
            first.request(owner)
            first.authorize(owner, first.pin)
            first.clear(owner)
            restarted = Pairing()
            returning = SimpleNamespace(peer=owner.peer)
            restarted.request(returning)
            self.assertIs(restarted.active, returning)
            restarted.clear(returning)
            unknown = SimpleNamespace(peer='/adapter/dev_CC_DD')
            restarted.request(unknown)
            self.assertIsNone(restarted.active)
            self.assertIsNotNone(restarted.pin)
            restarted.clear(unknown)
            path = restarted.history_path()
            path.write_text(path.read_text().replace('"boot_id": "', '"boot_id": "previous-'))
            rebooted = Pairing()
            rebooted.request(returning)
            self.assertIsNone(rebooted.active)
            self.assertIsNotNone(rebooted.pin)
