import unittest
from unittest.mock import Mock, AsyncMock

from dbus_next import DBusError, Variant
from transports.bluez_policy import ConnectionPolicy, PairingAgent
from transports.bluez_gatt import Advertisement, Characteristic, COMMAND_FLAGS, EVENT_FLAGS, prepare_adapter
from transports.framing import COMMAND, EVENT, SERVICE


class BlePolicyTests(unittest.TestCase):
    def test_advertisement_is_discoverable_even_when_adapter_is_not(self):
        advertisement = Advertisement()
        self.assertEqual(advertisement.Type, 'peripheral')
        self.assertEqual(advertisement.ServiceUUIDs, [SERVICE])
        self.assertTrue(advertisement.Discoverable)
        self.assertEqual(advertisement.DiscoverableTimeout, 0)

    def test_gatt_uses_application_pin_instead_of_native_pairing(self):
        self.assertEqual(COMMAND_FLAGS, ['write'])
        self.assertEqual(EVENT_FLAGS, ['notify'])

    def test_only_one_peer_can_own_pairing_and_release_resets_security(self):
        policy = ConnectionPolicy()
        agent = PairingAgent(policy)
        agent.RequestAuthorization('/peer/one')
        agent.AuthorizeService('/peer/one', SERVICE)
        with self.assertRaises(DBusError):
            agent.RequestAuthorization('/peer/two')
        with self.assertRaises(DBusError):
            agent.AuthorizeService('/peer/one', 'unrelated-service')
        policy.secured = True
        self.assertFalse(policy.release('/peer/two'))
        self.assertTrue(policy.release('/peer/one'))
        self.assertFalse(policy.secured)
        agent.RequestAuthorization('/peer/two')
        agent.Cancel()
        self.assertIsNone(policy.owner)

    def test_gatt_rejects_unsubscribed_unknown_peer_invalid_size_and_second_peer(self):
        policy = ConnectionPolicy()
        session = Mock()
        command = Characteristic(COMMAND, ['write'], session, policy)
        event = Characteristic(EVENT, ['notify'], session, policy)
        command.events, event.command = event, command
        options = {'device': Variant('o', '/peer/one')}
        with self.assertRaises(DBusError):
            command.WriteValue(b'0' * 8, options)
        event.StartNotify()
        for frame, peer in ((b'0' * 7, options), (b'0' * 21, options), (b'0' * 8, {})):
            with self.assertRaises(DBusError):
                command.WriteValue(frame, peer)
        command.WriteValue(b'0' * 8, options)
        self.assertTrue(policy.secured)
        self.assertEqual(command.queue.qsize(), 1)
        with self.assertRaises(DBusError):
            command.WriteValue(b'0' * 8, {'device': Variant('o', '/peer/two')})
        event.StopNotify()
        self.assertFalse(policy.secured)
        self.assertTrue(command.queue.empty())
        session.disconnect.assert_called_once()


class AdapterStartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_enables_radio_discovery_pairing_without_timeouts(self):
        properties = Mock()
        state = {'Connectable': Variant('b', False)}
        async def write(interface, name, value):
            state[name] = value
        properties.call_set = AsyncMock(side_effect=write)
        properties.call_get_all = AsyncMock(side_effect=lambda interface: dict(state))
        result = await prepare_adapter(properties)
        for name in ('Powered', 'Connectable', 'Pairable', 'Discoverable'):
            self.assertTrue(result[name])
        self.assertEqual(result['Alias'], 'RobotVASF SER')
        self.assertEqual(result['DiscoverableTimeout'], 0)
        self.assertEqual(result['PairableTimeout'], 0)
        commands = [call.args[1] for call in properties.call_set.call_args_list]
        self.assertLess(commands.index('DiscoverableTimeout'), commands.index('Discoverable'))

    async def test_older_bluez_without_connectable_property_uses_supported_settings(self):
        properties = Mock()
        properties.call_get_all = AsyncMock(return_value={})
        properties.call_set = AsyncMock()
        await prepare_adapter(properties)
        names = [call.args[1] for call in properties.call_set.call_args_list]
        self.assertNotIn('Connectable', names)
        self.assertIn('Powered', names)
        self.assertIn('Pairable', names)
        self.assertIn('Discoverable', names)

    async def test_restart_does_not_reapply_already_configured_adapter(self):
        properties = Mock()
        state = {name: Variant(signature, value) for name, signature, value in (
            ('Powered', 'b', True), ('Connectable', 'b', True),
            ('Alias', 's', 'RobotVASF SER'), ('PairableTimeout', 'u', 0),
            ('DiscoverableTimeout', 'u', 0), ('Pairable', 'b', True), ('Discoverable', 'b', True),
        )}
        properties.call_get_all = AsyncMock(return_value=state)
        properties.call_set = AsyncMock(side_effect=DBusError('org.bluez.Error.Failed', 'already configured'))
        self.assertEqual((await prepare_adapter(properties))['Connectable'], True)
        properties.call_set.assert_not_awaited()
