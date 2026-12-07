"""BlueZ GATT registration. Requires the system D-Bus and a BLE peripheral adapter."""
import asyncio
import logging
import time
from contextlib import suppress

from dbus_next import BusType, Variant, PropertyAccess, DBusError, MessageType
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, dbus_property, method

from transports.framing import SERVICE, COMMAND, EVENT, MAX_FRAME_BYTES
from transports.outbound import topic, OutboundQueue
from transports.bluez_policy import ConnectionPolicy, PairingAgent, ConnectionWatchdog
from runtime.device_settings import settings

LOGGER = logging.getLogger("uvicorn.error")
ROOT = "/org/robotvasf/ser"
SERVICE_PATH = ROOT + "/service"
# O Web Bluetooth no Chromium/Linux não fornece um agente de confirmação
# de pareamento ao BlueZ. A autenticação é feita pelo PIN de curta duração do
# protocolo RobotVASF, antes de qualquer comando da aplicação ser aceito.
COMMAND_FLAGS = ["write"]
EVENT_FLAGS = ["notify"]
_adapter_recovery_after = 0.0


class ObjectManager(ServiceInterface):
    def __init__(self, objects):
        super().__init__("org.freedesktop.DBus.ObjectManager")
        self.objects = objects

    @method()
    def GetManagedObjects(self) -> 'a{oa{sa{sv}}}':
        return self.objects


class GattService(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.GattService1")

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> 's':
        return SERVICE

    @dbus_property(access=PropertyAccess.READ)
    def Primary(self) -> 'b':
        return True


class Characteristic(ServiceInterface):
    def __init__(self, uuid, flags, session, policy=None):
        super().__init__("org.bluez.GattCharacteristic1")
        self.uuid, self.flags, self.session = uuid, flags, session
        self.policy = policy if policy is not None else ConnectionPolicy()
        self.notifying = False
        self.events = None
        self.command = None
        self.peer = None
        self.value = b""
        self.queue = asyncio.Queue(maxsize=4096)
        self.notify_lock = asyncio.Lock()
        self.processing_command = False
        self.last_write = time.monotonic()

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> 's':
        return self.uuid

    @dbus_property(access=PropertyAccess.READ)
    def Service(self) -> 'o':
        return SERVICE_PATH

    @dbus_property(access=PropertyAccess.READ)
    def Flags(self) -> 'as':
        return self.flags

    @dbus_property(access=PropertyAccess.READ)
    def Notifying(self) -> 'b':
        return self.notifying

    @dbus_property(access=PropertyAccess.READ)
    def Value(self) -> 'ay':
        return self.value

    @method()
    def StartNotify(self):
        self.notifying = True
        LOGGER.info("SER BLE notificações ativadas")
        self.emit_properties_changed({"Notifying": True})

    @method()
    def StopNotify(self):
        self.notifying = False
        LOGGER.info("SER BLE notificações desativadas")
        self.reset_connection()
        self.emit_properties_changed({"Notifying": False})

    def reset_connection(self):
        # Session ownership and the CCCD subscription have different lifetimes.
        # Only BlueZ's StartNotify/StopNotify may change Notifying. For bonded
        # peers BlueZ can retain/restore the CCCD without another StartNotify.
        self.policy.secured = False
        self.session.disconnect()
        if self.command:
            self.command.peer = None
            while not self.command.queue.empty():
                self.command.queue.get_nowait()

    @method()
    def WriteValue(self, value: 'ay', options: 'a{sv}'):
        if not self.events or not self.events.notifying:
            LOGGER.warning("SER BLE escrita recusada: notificações inativas")
            raise DBusError("org.bluez.Error.NotPermitted", "Assine as notificações antes de escrever")
        mtu = options.get("mtu")
        frame_bytes = max(20, min(MAX_FRAME_BYTES, int(mtu.value) - 3)) if mtu else 20
        if not 8 <= len(value) <= frame_bytes:
            raise DBusError("org.bluez.Error.InvalidValueLength", "Quadro excede o MTU negociado")
        device = options.get("device")
        peer = device.value if device else None
        if peer is None:
            raise DBusError("org.bluez.Error.NotAuthorized", "Dispositivo BLE não identificado")
        if self.peer is not None and self.peer != peer:
            raise DBusError("org.bluez.Error.NotAuthorized", "SER ocupado por outro cliente")
        if len(value) >= 7 and value[3] == 0 and value[4] == 0:
            LOGGER.info("SER BLE início de transferência=%s quadros=%s",
                        int.from_bytes(value[1:3], "big"), int.from_bytes(value[5:7], "big"))
        self.policy.claim(peer)
        self.peer = peer
        self.session.peer = peer
        self.session.negotiated_frame_bytes = frame_bytes
        if self.session.multiplex is True:
            self.session.frame_bytes = frame_bytes
        try:
            self.queue.put_nowait(bytes(value))
            self.last_write = time.monotonic()
            self.policy.secured = True
        except asyncio.QueueFull:
            raise DBusError("org.bluez.Error.InProgress", "Fila GATT cheia") from None

    async def run(self):
        async def publish():
            while True:
                packets = await self.session.events.get()
                generation = self.session.generation
                while generation == self.session.generation and (self.processing_command or not self.queue.empty() or self.session.receiver.parts):
                    await asyncio.sleep(.005)
                if generation == self.session.generation:
                    await self.notify(packets, telemetry=bool(topic(packets)))
        publisher = asyncio.create_task(publish())
        monitor = asyncio.create_task(self.session.monitor())
        try:
            await self.process()
        finally:
            publisher.cancel()
            monitor.cancel()
            await asyncio.gather(publisher, monitor, return_exceptions=True)
            await self.session.close()

    async def notify(self, packets, telemetry=False):
        if not packets:
            return
        started = time.monotonic()
        generation = self.session.generation
        # Legacy peers require atomic messages. Multiplex peers permit responses
        # between telemetry fragments, with one lock held for a single frame.
        multiplex = self.session.multiplex is True
        async def emit(frame):
            if generation != self.session.generation:
                return False
            if self.events.notifying and self.policy.secured:
                self.events.value = frame
                self.events.emit_properties_changed({"Value": frame})
                # Short cooperative bursts; do not queue an entire large message
                # into BlueZ before the command task can run.
                await asyncio.sleep(max(.002, len(frame) / 16000) if multiplex else .01)
            return True
        async def reliable_events():
            pending = self.session.events
            if isinstance(pending, OutboundQueue) and not self.processing_command and self.queue.empty() and not self.session.receiver.parts:
                urgent = pending.get_reliable_nowait()
                if urgent is not None:
                    await self.notify(urgent)

        if telemetry and multiplex:
            for frame in packets:
                await reliable_events()
                while self.processing_command or not self.queue.empty() or self.session.receiver.parts or self.session.telemetry_paused():
                    if generation != self.session.generation:
                        return
                    await reliable_events()
                    await asyncio.sleep(.005)
                async with self.notify_lock:
                    if not await emit(frame):
                        return
        else:
            async with self.notify_lock:
                for frame in packets:
                    if not await emit(frame):
                        return
        if len(packets) > 50:
            LOGGER.info("SER BLE envio: frames=%s tempo=%.3fs", len(packets), time.monotonic() - started)

    async def process(self):
        while True:
            value = await self.queue.get()
            try:
                generation = self.session.generation
                self.processing_command = True
                self.session.transport_busy = True
                packets = await self.session.write(value)
                if packets and generation == self.session.generation:
                    await self.notify(packets)
            except ValueError as error:
                LOGGER.warning("SER BLE quadro rejeitado: %s", error)
                self.session.receiver.reset()
            finally:
                self.processing_command = False
                self.session.transport_busy = False


class Advertisement(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.LEAdvertisement1")

    @dbus_property(access=PropertyAccess.READ)
    def Type(self) -> 's':
        return "peripheral"

    @dbus_property(access=PropertyAccess.READ)
    def ServiceUUIDs(self) -> 'as':
        return [SERVICE]

    @dbus_property(access=PropertyAccess.READ)
    def Discoverable(self) -> 'b':
        return True

    @dbus_property(access=PropertyAccess.READ)
    def DiscoverableTimeout(self) -> 'q':
        return 0

    @dbus_property(access=PropertyAccess.READ)
    def LocalName(self) -> 's':
        return settings.name()

    @method()
    def Release(self):
        pass


async def prepare_adapter(properties):
    """Estado inicial do SER; os controles da UI podem alterá-lo depois."""
    interface = 'org.bluez.Adapter1'
    state = await properties.call_get_all(interface)

    async def change(name, signature, value):
        if name in state and state[name].value == value:
            return
        try:
            await properties.call_set(interface, name, Variant(signature, value))
        except DBusError as error:
            raise RuntimeError(f'Configuração Bluetooth {name}: {error.type}: {error}') from error
        state[name] = Variant(signature, value)

    await change('Powered', 'b', True)
    state = await properties.call_get_all(interface)
    if 'Connectable' in state:
        await change('Connectable', 'b', True)
    for name, signature, value in (
        ('Alias', 's', settings.name()),
        ('PairableTimeout', 'u', 0), ('DiscoverableTimeout', 'u', 0),
        ('Pairable', 'b', True), ('Discoverable', 'b', True),
    ):
        await change(name, signature, value)
    return {name: item.value for name, item in (await properties.call_get_all(interface)).items()
            if name in ('Address', 'Alias', 'Powered', 'Connectable', 'Pairable', 'Discoverable',
                        'PairableTimeout', 'DiscoverableTimeout')}


async def register_advertisement(advertising, properties):
    """Recover controller command timeouts rather than retrying a wedged radio forever."""
    global _adapter_recovery_after
    for attempt in range(5):
        try:
            await advertising.call_register_advertisement(ROOT + "/advertisement", {})
            return
        except DBusError as error:
            LOGGER.warning("SER BLE anúncio recusado (tentativa %s/5): %s", attempt + 1, error)
            if attempt == 4:
                raise
            if attempt == 1 and time.monotonic() >= _adapter_recovery_after:
                # No application session is available before registration succeeds.
                # A cooldown bounds recovery even when the supervisor restarts serve().
                _adapter_recovery_after = time.monotonic() + 120
                LOGGER.warning("SER BLE recuperando controlador após falhas repetidas de anúncio")
                await properties.call_set('org.bluez.Adapter1', 'Powered', Variant('b', False))
                await asyncio.sleep(.5)
                await prepare_adapter(properties)
            await asyncio.sleep(1)



async def refresh_advertisement(advertising, properties):
    """Renew discovery after releasing a link whose browser stopped responding."""
    try:
        await advertising.call_unregister_advertisement(ROOT + "/advertisement")
    except DBusError as error:
        if error.type != "org.bluez.Error.DoesNotExist":
            raise
    await register_advertisement(advertising, properties)
    LOGGER.info("SER BLE anúncio renovado após liberar enlace inativo")


async def serve(session, on_ready=None):
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    worker = None
    disconnected = None
    monitor = None
    advertising = None
    agent_manager = None
    gatt_manager = None
    policy = None
    try:
        bluez = bus.get_proxy_object("org.bluez", "/", await bus.introspect("org.bluez", "/"))
        objects = await bluez.get_interface("org.freedesktop.DBus.ObjectManager").call_get_managed_objects()
        adapter = next(path for path, interfaces in objects.items()
                       if "org.bluez.GattManager1" in interfaces and "org.bluez.LEAdvertisingManager1" in interfaces)
        proxy = bus.get_proxy_object("org.bluez", adapter, await bus.introspect("org.bluez", adapter))
        properties = proxy.get_interface("org.freedesktop.DBus.Properties")
        adapter_state = await prepare_adapter(properties)
        LOGGER.info("SER BLE adaptador inicializado: %s", adapter_state)
        policy = ConnectionPolicy()
        for peer, interfaces in objects.items():
            if interfaces.get("org.bluez.Device1", {}).get("Paired", Variant("b", False)).value:
                policy.paired.add(peer)
        command = Characteristic(COMMAND, COMMAND_FLAGS, session, policy)
        events = Characteristic(EVENT, EVENT_FLAGS, session, policy)
        command.events = events
        events.command = command
        manager = bus.get_proxy_object("org.bluez", "/org/bluez", await bus.introspect("org.bluez", "/org/bluez"))
        agent_manager = manager.get_interface("org.bluez.AgentManager1")
        bus.export(ROOT + "/agent", PairingAgent(policy))
        await agent_manager.call_register_agent(ROOT + "/agent", "NoInputNoOutput")
        await agent_manager.call_request_default_agent(ROOT + "/agent")

        async def reject_peer(peer):
            try:
                remote = bus.get_proxy_object("org.bluez", peer, await bus.introspect("org.bluez", peer))
                await asyncio.wait_for(remote.get_interface("org.bluez.Device1").call_disconnect(), 5)
                return True
            except DBusError as error:
                return error.type in {"org.bluez.Error.NotConnected", "org.freedesktop.DBus.Error.UnknownObject"}
            except (OSError, TimeoutError):
                return False

        connection_states = {}

        def connection_changed(peer, connected):
            if not peer.startswith(adapter + "/dev_"):
                return
            if connection_states.get(peer) != connected:
                LOGGER.info("SER BLE conexão peer=%s connected=%s", peer, connected)
                connection_states[peer] = connected
            if connected:
                try:
                    policy.claim(peer)
                except DBusError:
                    LOGGER.warning("SER BLE recusou segundo peer=%s; owner=%s", peer, policy.owner)
                    asyncio.create_task(reject_peer(peer))
            elif policy.release(peer):
                events.reset_connection()

        def signal(message):
            if message.message_type == MessageType.SIGNAL and message.interface == "org.freedesktop.DBus.Properties" and message.member == "PropertiesChanged":
                interface, changed, *_ = message.body
                if interface == "org.bluez.Device1" and "Paired" in changed:
                    LOGGER.info("SER BLE pareamento peer=%s paired=%s", message.path, changed["Paired"].value)
                    if changed["Paired"].value:
                        policy.paired.add(message.path)
                    else:
                        policy.paired.discard(message.path)
                        if policy.owner == message.path:
                            events.reset_connection()
                if interface == "org.bluez.Device1" and "Connected" in changed:
                    connection_changed(message.path, changed["Connected"].value)

        bus.add_message_handler(signal)
        daemon = bus.get_proxy_object("org.freedesktop.DBus", "/org/freedesktop/DBus", await bus.introspect("org.freedesktop.DBus", "/org/freedesktop/DBus"))
        await daemon.get_interface("org.freedesktop.DBus").call_add_match("type='signal',sender='org.bluez',interface='org.freedesktop.DBus.Properties',member='PropertiesChanged'")

        async def watch_connections():
            advertised_name = settings.name()
            watchdog = ConnectionWatchdog()
            while True:
                if policy.agent_released:
                    raise RuntimeError("Agente de pareamento BLE removido")
                if settings.name() != advertised_name:
                    await properties.call_set('org.bluez.Adapter1', 'Alias', Variant('s', settings.name()))
                    await advertising.call_unregister_advertisement(ROOT + "/advertisement")
                    await advertising.call_register_advertisement(ROOT + "/advertisement", {})
                    advertised_name = settings.name()
                    LOGGER.info("SER BLE nome atualizado: %s", advertised_name)
                devices = await bluez.get_interface("org.freedesktop.DBus.ObjectManager").call_get_managed_objects()
                adapter_interfaces = devices.get(adapter, {})
                radio = adapter_interfaces.get("org.bluez.Adapter1", {})
                if not radio.get("Powered", Variant("b", False)).value:
                    raise RuntimeError("Controlador Bluetooth desligado ou removido")
                registered = adapter_interfaces.get("org.bluez.LEAdvertisingManager1", {}).get("ActiveInstances")
                if registered is not None and registered.value == 0:
                    raise RuntimeError("Anúncio BLE removido pelo controlador")
                for peer, interfaces in devices.items():
                    device = interfaces.get("org.bluez.Device1", {})
                    if "Paired" in device:
                        if device["Paired"].value:
                            policy.paired.add(peer)
                        else:
                            policy.paired.discard(peer)
                    if "Connected" in device:
                        connection_changed(peer, device["Connected"].value)
                if policy.owner and policy.owner not in devices:
                    connection_changed(policy.owner, False)
                peer = policy.owner
                if watchdog.expired(peer, events.notifying, command.last_write, time.monotonic(), session.background_until):
                    LOGGER.warning("SER BLE liberando enlace inativo peer=%s notificações=%s", peer, events.notifying)
                    # Clear application state before waiting for BlueZ to release the link.
                    events.reset_connection()
                    if not await reject_peer(peer):
                        raise RuntimeError("Controlador Bluetooth não liberou o enlace inativo")
                    await refresh_advertisement(advertising, properties)
                    watchdog = ConnectionWatchdog()
                await asyncio.sleep(.5)
        managed = {
            SERVICE_PATH: {"org.bluez.GattService1": {"UUID": Variant("s", SERVICE), "Primary": Variant("b", True)}},
        }
        for name, characteristic in (("command", command), ("event", events)):
            path = SERVICE_PATH + "/" + name
            bus.export(path, characteristic)
            managed[path] = {"org.bluez.GattCharacteristic1": {
                "UUID": Variant("s", characteristic.uuid), "Service": Variant("o", SERVICE_PATH),
                "Flags": Variant("as", characteristic.flags),
            }}
        bus.export(ROOT, ObjectManager(managed))
        bus.export(SERVICE_PATH, GattService())
        bus.export(ROOT + "/advertisement", Advertisement())
        gatt_manager = proxy.get_interface("org.bluez.GattManager1")
        await gatt_manager.call_register_application(ROOT, {})
        advertising = proxy.get_interface("org.bluez.LEAdvertisingManager1")
        # A previous backend can leave a physical link without an application owner.
        for peer, interfaces in objects.items():
            if interfaces.get("org.bluez.Device1", {}).get("Connected", Variant("b", False)).value:
                await reject_peer(peer)
        await register_advertisement(advertising, properties)
        LOGGER.info("SER BLE anúncio ativo: nome=%s serviço=%s", settings.name(), SERVICE)
        if on_ready:
            on_ready()
        worker = asyncio.create_task(command.run())
        disconnected = asyncio.create_task(bus.wait_for_disconnect())
        monitor = asyncio.create_task(watch_connections())
        done, _ = await asyncio.wait([worker, disconnected, monitor], return_when=asyncio.FIRST_COMPLETED)
        if disconnected in done:
            raise RuntimeError("Conexão BlueZ/D-Bus encerrada")
        if monitor in done:
            await monitor
        await worker
    finally:
        if policy and policy.owner:
            await reject_peer(policy.owner)
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        if disconnected:
            disconnected.cancel()
            await asyncio.gather(disconnected, return_exceptions=True)
        if monitor:
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)
        if advertising is not None:
            with suppress(Exception):
                await advertising.call_unregister_advertisement(ROOT + "/advertisement")
        if agent_manager is not None:
            with suppress(Exception):
                await agent_manager.call_unregister_agent(ROOT + "/agent")
        if gatt_manager is not None:
            with suppress(Exception):
                await gatt_manager.call_unregister_application(ROOT)
        bus.disconnect()
