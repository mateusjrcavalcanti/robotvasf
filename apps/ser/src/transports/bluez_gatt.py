"""BlueZ GATT registration. Requires the system D-Bus and a BLE peripheral adapter."""
import asyncio
import logging

from dbus_next import BusType, Variant, PropertyAccess, DBusError, MessageType
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, dbus_property, method

from transports.framing import SERVICE, COMMAND, EVENT
from transports.bluez_policy import ConnectionPolicy, PairingAgent

LOGGER = logging.getLogger("uvicorn.error")
ROOT = "/org/robotvasf/ser"
SERVICE_PATH = ROOT + "/service"
# O Web Bluetooth no Chromium/Linux não fornece um agente de confirmação
# de pareamento ao BlueZ. A autenticação é feita pelo PIN de curta duração do
# protocolo RobotVASF, antes de qualquer comando da aplicação ser aceito.
COMMAND_FLAGS = ["write"]
EVENT_FLAGS = ["notify"]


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
        self.emit_properties_changed({"Notifying": True})

    @method()
    def StopNotify(self):
        self.notifying = False
        self.policy.secured = False
        self.session.disconnect()
        if self.command:
            self.command.peer = None
            while not self.command.queue.empty():
                self.command.queue.get_nowait()
        self.emit_properties_changed({"Notifying": False})

    @method()
    def WriteValue(self, value: 'ay', options: 'a{sv}'):
        if not self.events or not self.events.notifying:
            raise DBusError("org.bluez.Error.NotPermitted", "Assine as notificações antes de escrever")
        if not 8 <= len(value) <= 20:
            raise DBusError("org.bluez.Error.InvalidValueLength", "Quadro deve ter de 8 a 20 bytes")
        device = options.get("device")
        peer = device.value if device else None
        if peer is None:
            raise DBusError("org.bluez.Error.NotAuthorized", "Dispositivo BLE não identificado")
        if self.peer is not None and self.peer != peer:
            raise DBusError("org.bluez.Error.NotAuthorized", "SER ocupado por outro cliente")
        self.policy.claim(peer)
        self.peer = peer
        try:
            self.queue.put_nowait(bytes(value))
            self.policy.secured = True
        except asyncio.QueueFull:
            raise DBusError("org.bluez.Error.InProgress", "Fila GATT cheia") from None

    async def run(self):
        async def publish():
            while True:
                await self.notify(await self.session.events.get())
        publisher = asyncio.create_task(publish())
        monitor = asyncio.create_task(self.session.monitor())
        try:
            await self.process()
        finally:
            publisher.cancel()
            monitor.cancel()
            await asyncio.gather(publisher, monitor, return_exceptions=True)
            await self.session.close()

    async def notify(self, packets):
        async with self.notify_lock:
            for frame in packets:
                if self.events.notifying and self.policy.secured:
                    self.events.value = frame
                    self.events.emit_properties_changed({"Value": frame})
                    await asyncio.sleep(.02)

    async def process(self):
        while True:
            value = await self.queue.get()
            try:
                generation = self.session.generation
                packets = await self.session.write(value)
                if generation == self.session.generation:
                    await self.notify(packets)
            except ValueError:
                self.session.receiver.reset()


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
        return "RobotVASF SER"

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
        ('Alias', 's', 'RobotVASF SER'),
        ('PairableTimeout', 'u', 0), ('DiscoverableTimeout', 'u', 0),
        ('Pairable', 'b', True), ('Discoverable', 'b', True),
    ):
        await change(name, signature, value)
    return {name: item.value for name, item in (await properties.call_get_all(interface)).items()
            if name in ('Address', 'Alias', 'Powered', 'Connectable', 'Pairable', 'Discoverable',
                        'PairableTimeout', 'DiscoverableTimeout')}



async def serve(session, on_ready=None):
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    worker = None
    disconnected = None
    monitor = None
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
                await remote.get_interface("org.bluez.Device1").call_disconnect()
            except (DBusError, OSError):
                pass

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
                events.StopNotify()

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
                            events.StopNotify()
                if interface == "org.bluez.Device1" and "Connected" in changed:
                    connection_changed(message.path, changed["Connected"].value)

        bus.add_message_handler(signal)
        daemon = bus.get_proxy_object("org.freedesktop.DBus", "/org/freedesktop/DBus", await bus.introspect("org.freedesktop.DBus", "/org/freedesktop/DBus"))
        await daemon.get_interface("org.freedesktop.DBus").call_add_match("type='signal',sender='org.bluez',interface='org.freedesktop.DBus.Properties',member='PropertiesChanged'")

        async def watch_connections():
            while True:
                if policy.agent_released:
                    raise RuntimeError("Agente de pareamento BLE removido")
                devices = await bluez.get_interface("org.freedesktop.DBus.ObjectManager").call_get_managed_objects()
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
        await proxy.get_interface("org.bluez.GattManager1").call_register_application(ROOT, {})
        await proxy.get_interface("org.bluez.LEAdvertisingManager1").call_register_advertisement(ROOT + "/advertisement", {})
        LOGGER.info("SER BLE anúncio ativo: nome=RobotVASF SER serviço=%s", SERVICE)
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
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        if disconnected:
            disconnected.cancel()
            await asyncio.gather(disconnected, return_exceptions=True)
        if monitor:
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)
        bus.disconnect()
