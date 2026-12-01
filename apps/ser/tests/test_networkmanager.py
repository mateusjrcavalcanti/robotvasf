import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from dbus_next import MessageType, Variant
from adapters.raspberry_pi.networkmanager_wifi import NetworkManagerWifi, access_point


class NetworkManagerTests(unittest.TestCase):
    def test_access_point_reports_security_and_real_active_path(self):
        props = {'Ssid': Variant('ay', 'Rede ação'.encode()), 'Strength': Variant('y', 83),
                 'RsnFlags': Variant('u', 0x100)}
        item = access_point('/ap/1', props, '/ap/1', {'Rede ação'})
        self.assertEqual(item['ssid'], 'Rede ação')
        self.assertTrue(item['connected'])
        self.assertTrue(item['secured'])
        self.assertTrue(item['saved'])
        self.assertFalse(access_point('/ap/2', props, '/ap/1', set())['connected'])

    def test_dbus_errors_propagate_without_reporting_success(self):
        bus = SimpleNamespace(call=AsyncMock(return_value=SimpleNamespace(
            message_type=MessageType.ERROR, body=['Not authorized'], error_name='org.test.Denied')))
        with self.assertRaisesRegex(RuntimeError, 'Not authorized'):
            asyncio.run(NetworkManagerWifi._call(bus, '/org/test', 'org.test.Interface', 'Test'))

    def test_read_cache_is_invalidated_by_network_change(self):
        wifi = NetworkManagerWifi()
        before = {'wifi': 'conectado', 'wifi_network': {'ssid': 'SER'}}
        after = {'wifi': 'desconectado', 'wifi_network': None}
        with patch.object(wifi, '_execute', new=AsyncMock(side_effect=[before, None, after])) as execute:
            self.assertEqual(wifi.execute('details'), before)
            self.assertEqual(wifi.execute('details'), before)
            self.assertEqual(execute.await_count, 1)
            wifi.execute('disconnect')
            self.assertEqual(wifi.execute('details'), after)

    def test_timeout_is_reported_as_connectivity_error(self):
        with patch.object(NetworkManagerWifi, '_execute', new=AsyncMock(side_effect=asyncio.TimeoutError)):
            with self.assertRaisesRegex(RuntimeError, 'NetworkManager indisponível'):
                NetworkManagerWifi().execute('details')
