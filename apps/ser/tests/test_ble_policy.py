import unittest
from unittest.mock import Mock, AsyncMock

from dbus_next import DBusError, Variant
from transports.bluez_policy import ConnectionPolicy, PairingAgent
from transports.bluez_gatt import Advertisement, Characteristic, COMMAND_FLAGS, EVENT_FLAGS, prepare_adapter
from transports.framing import COMMAND, EVENT, SERVICE
from runtime.device_settings import settings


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
        self.assertEqual(result['Alias'], settings.name())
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
            ('Alias', 's', settings.name()), ('PairableTimeout', 'u', 0),
            ('DiscoverableTimeout', 'u', 0), ('Pairable', 'b', True), ('Discoverable', 'b', True),
        )}
        properties.call_get_all = AsyncMock(return_value=state)
        properties.call_set = AsyncMock(side_effect=DBusError('org.bluez.Error.Failed', 'already configured'))
        self.assertEqual((await prepare_adapter(properties))['Connectable'], True)
        properties.call_set.assert_not_awaited()


class CommandPriorityTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_reply_does_not_wait_for_the_notification_lock(self):
        import asyncio
        session = Mock()
        command = Characteristic(COMMAND, ['write'], session)
        await command.notify_lock.acquire()
        try:
            await asyncio.wait_for(command.notify([]), .1)
        finally:
            command.notify_lock.release()

    async def test_partial_command_is_consumed_while_notification_channel_is_busy(self):
        import asyncio
        from transports.framing import Receiver, frames
        session = Mock()
        session.generation = 0
        session.receiver = Receiver()
        async def write(packet):
            session.receiver.accept(packet)
            return []
        session.write = AsyncMock(side_effect=write)
        command = Characteristic(COMMAND, ['write'], session)
        packets = frames({'version': 1, 'id': 1, 'type': 'program.upload', 'payload': {'data': 'x' * 100}}, 1)
        await command.notify_lock.acquire()
        worker = asyncio.create_task(command.process())
        try:
            for packet in packets[:-1]:
                command.queue.put_nowait(packet)
            async def wait_for_consumption():
                while session.write.await_count < len(packets) - 1:
                    await asyncio.sleep(.001)
            await asyncio.wait_for(wait_for_consumption(), .2)
            self.assertEqual(len(session.receiver.parts), len(packets) - 1)
        finally:
            worker.cancel()
            command.notify_lock.release()
            await asyncio.gather(worker, return_exceptions=True)


class ConnectionWatchdogTests(unittest.TestCase):
    def test_recovers_subscribed_link_without_commands_even_if_bluez_keeps_notify_true(self):
        from transports.bluez_policy import ConnectionWatchdog
        watchdog = ConnectionWatchdog()
        self.assertFalse(watchdog.expired('/peer/one', True, 10, 10))
        self.assertFalse(watchdog.expired('/peer/one', True, 10, 189))
        self.assertTrue(watchdog.expired('/peer/one', True, 10, 190))

    def test_keepalive_and_background_timer_delay_preserve_a_live_connection(self):
        from transports.bluez_policy import ConnectionWatchdog
        watchdog = ConnectionWatchdog()
        for now in range(0, 601, 60):
            self.assertFalse(watchdog.expired('/peer/one', True, now, now))
            self.assertFalse(watchdog.expired('/peer/one', True, now, now + 60))

    def test_hidden_browser_lease_survives_suspended_timers_but_is_bounded(self):
        from transports.bluez_policy import ConnectionWatchdog
        watchdog = ConnectionWatchdog()
        self.assertFalse(watchdog.expired('/peer/one', True, 0, 0, 1800))
        self.assertFalse(watchdog.expired('/peer/one', True, 0, 600, 1800))
        self.assertFalse(watchdog.expired('/peer/one', True, 0, 1799, 1800))
        self.assertTrue(watchdog.expired('/peer/one', True, 0, 1800, 1800))
        self.assertFalse(watchdog.expired('/peer/one', True, 1801, 1801, 0))
        self.assertTrue(watchdog.expired('/peer/one', True, 1801, 1981, 0))

    def test_discovery_timeout_and_owner_change_have_independent_deadlines(self):
        from transports.bluez_policy import ConnectionWatchdog
        watchdog = ConnectionWatchdog()
        self.assertFalse(watchdog.expired('/peer/one', False, 0, 0))
        self.assertTrue(watchdog.expired('/peer/one', False, 0, 30))
        self.assertFalse(watchdog.expired('/peer/two', False, 0, 30))
        self.assertFalse(watchdog.expired('/peer/two', True, 0, 59))
        self.assertFalse(watchdog.expired(None, False, 0, 1000))


class AdvertisementRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_releasing_an_abandoned_link_renews_the_advertisement(self):
        from transports.bluez_gatt import refresh_advertisement, ROOT
        advertising, properties = Mock(), Mock()
        advertising.call_unregister_advertisement = AsyncMock()
        advertising.call_register_advertisement = AsyncMock()
        await refresh_advertisement(advertising, properties)
        advertising.call_unregister_advertisement.assert_awaited_once_with(ROOT + "/advertisement")
        advertising.call_register_advertisement.assert_awaited_once_with(ROOT + "/advertisement", {})
        properties.call_set.assert_not_called()

    async def test_healthy_registration_does_not_reset_the_adapter(self):
        from transports.bluez_gatt import register_advertisement
        advertising, properties = Mock(), Mock()
        advertising.call_register_advertisement = AsyncMock()
        properties.call_set = AsyncMock()
        await register_advertisement(advertising, properties)
        advertising.call_register_advertisement.assert_awaited_once()
        properties.call_set.assert_not_awaited()

    async def test_repeated_registration_failure_resets_radio_once_and_restores_settings(self):
        from unittest.mock import patch
        import transports.bluez_gatt as gatt
        advertising, properties = Mock(), Mock()
        failure = DBusError('org.bluez.Error.Failed', 'Failed to register advertisement')
        advertising.call_register_advertisement = AsyncMock(side_effect=[failure, failure, None])
        properties.call_set = AsyncMock()
        with patch.object(gatt, '_adapter_recovery_after', 0), \
             patch.object(gatt, 'prepare_adapter', new=AsyncMock()) as prepare, \
             patch.object(gatt.asyncio, 'sleep', new=AsyncMock()):
            await gatt.register_advertisement(advertising, properties)
        self.assertEqual(advertising.call_register_advertisement.await_count, 3)
        self.assertEqual(properties.call_set.await_args.args[1], 'Powered')
        self.assertFalse(properties.call_set.await_args.args[2].value)
        prepare.assert_awaited_once_with(properties)

    async def test_recovery_cooldown_bounds_retries_and_propagates_failure(self):
        from unittest.mock import patch
        import transports.bluez_gatt as gatt
        advertising, properties = Mock(), Mock()
        advertising.call_register_advertisement = AsyncMock(side_effect=DBusError('org.bluez.Error.Failed', 'Failed'))
        properties.call_set = AsyncMock()
        with patch.object(gatt, '_adapter_recovery_after', float('inf')), \
             patch.object(gatt.asyncio, 'sleep', new=AsyncMock()):
            with self.assertRaises(DBusError):
                await gatt.register_advertisement(advertising, properties)
        self.assertEqual(advertising.call_register_advertisement.await_count, 5)
        properties.call_set.assert_not_awaited()


class SubscriptionLifecycleTests(unittest.TestCase):
    def test_link_cleanup_preserves_bluez_subscription_and_resets_authorization(self):
        session = Mock()
        session.multiplex = False
        policy = ConnectionPolicy()
        command = Characteristic(COMMAND, ['write'], session, policy)
        events = Characteristic(EVENT, ['notify'], session, policy)
        command.events, events.command = events, command
        events.StartNotify()
        command.WriteValue(b'0' * 8, {'device': Variant('o', '/peer/one')})
        self.assertTrue(policy.secured)
        events.reset_connection()
        self.assertTrue(events.notifying)
        self.assertFalse(policy.secured)
        self.assertIsNone(command.peer)
        self.assertTrue(command.queue.empty())
        session.disconnect.assert_called_once()
        # Restored bonded CCCD need not produce another StartNotify call.
        command.WriteValue(b'0' * 8, {'device': Variant('o', '/peer/one')})
        self.assertEqual(command.queue.qsize(), 1)
        # A genuine CCCD disable still rejects writes until re-enabled.
        events.StopNotify()
        self.assertFalse(events.notifying)
        with self.assertRaises(DBusError):
            command.WriteValue(b'0' * 8, {'device': Variant('o', '/peer/one')})
