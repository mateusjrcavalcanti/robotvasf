import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from dbus_next import Variant

from adapters.raspberry_pi.connectivity import LinuxConnectivity
from adapters.raspberry_pi.networkmanager_wifi import NetworkManagerWifi, NM
from transports.pairing import Pairing
from runtime.device_settings import DeviceSettings


class UiConnectivityTests(unittest.TestCase):
    def test_settings_revision_changes_only_after_valid_update(self):
        settings = DeviceSettings(simulation=True)
        before = settings.revision
        settings.set_name('novo-ser')
        settings.set_volume(25)
        self.assertEqual(settings.revision, before + 2)
        with self.assertRaises(ValueError): settings.set_name('Nome inválido')
        self.assertEqual(settings.revision, before + 2)

    def test_switch_blocks_unknown_clients_without_dropping_active_or_trusted(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'ROBOTVASF_SER_ASSETS': str(Path(directory) / 'assets')}):
            pairing = Pairing()
            owner = SimpleNamespace(peer='/adapter/dev_AA_BB', disconnect=Mock())
            pairing.request(owner)
            pairing.authorize(owner, pairing.pin)
            pairing.set_accepting(False)
            self.assertIs(pairing.active, owner)
            owner.disconnect.assert_not_called()
            pairing.clear(owner)
            returning = SimpleNamespace(peer=owner.peer)
            pairing.request(returning)
            self.assertIs(pairing.active, returning)
            pairing.clear(returning)
            with self.assertRaisesRegex(ValueError, 'desativados'):
                pairing.request(SimpleNamespace(peer='/adapter/dev_CC_DD'))

    def test_cancel_clears_only_pending_request(self):
        pairing = Pairing()
        pairing.trusted_peers = lambda: set()
        owner = SimpleNamespace(peer='unknown', disconnect=Mock())
        pairing.request(owner)
        pairing.cancel_pending()
        self.assertIsNone(pairing.status()['pin'])
        self.assertIsNone(pairing.owner)
        owner.disconnect.assert_called_once()
        self.assertTrue(pairing.accepting)

    def test_disconnect_targets_one_peer_and_rejects_invalid_ids(self):
        adapter = object.__new__(LinuxConnectivity)
        adapter._run = Mock(return_value='Device AA:BB:CC:DD:EE:01 First\nDevice AA:BB:CC:DD:EE:02 Second')
        adapter.disconnect_bluetooth('AA:BB:CC:DD:EE:02')
        self.assertEqual(adapter._run.call_args.args[0], ['bluetoothctl', 'disconnect', 'AA:BB:CC:DD:EE:02'])
        self.assertEqual(adapter._run.call_count, 2)
        with self.assertRaises(ValueError):
            adapter.disconnect_bluetooth('--help')
        with self.assertRaises(ValueError):
            adapter.disconnect_bluetooth('00:00:00:00:00:00')

    def test_saved_wifi_profile_is_activated_without_requiring_password(self):
        async def check():
            wifi = NetworkManagerWifi()
            bus = Mock()
            connect = AsyncMock(return_value=bus)
            async def call(_bus, path, interface, member, signature='', body=None):
                return {'GetDevices': [['/dev/wlan']], 'ListConnections': [['/profiles/saved']],
                        'GetSettings': [{'802-11-wireless': {'ssid': Variant('ay', b'SER')}}],
                        'GetAllAccessPoints': [['/ap/ser']], 'ActivateConnection': ['/active/one']}[member]
            async def props(_bus, path, interface):
                return {NM+'.Device': {'DeviceType': Variant('u', 2)},
                        NM+'.Device.Wireless': {'ActiveAccessPoint': Variant('o', '/')},
                        NM+'.AccessPoint': {'Ssid': Variant('ay', b'SER'), 'Strength': Variant('y', 80), 'RsnFlags': Variant('u', 0x100)},
                        NM+'.Connection.Active': {'State': Variant('u', 2)}}[interface]
            with patch('adapters.raspberry_pi.networkmanager_wifi.MessageBus', return_value=SimpleNamespace(connect=connect)), patch.object(wifi, '_call', side_effect=call) as command, patch.object(wifi, '_props', side_effect=props):
                await wifi._execute('connect', '', 'SER')
            activations = [item for item in command.call_args_list if item.args[3] == 'ActivateConnection']
            self.assertEqual(len(activations), 1)
            self.assertEqual(activations[0].args[5], ['/profiles/saved', '/dev/wlan', '/ap/ser'])
            bus.disconnect.assert_called_once()
        asyncio.run(check())
