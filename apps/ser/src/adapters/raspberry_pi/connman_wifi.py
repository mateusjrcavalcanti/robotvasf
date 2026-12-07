"""Wi-Fi embarcado via ConnMan/D-Bus, sem senha em argumentos de processos."""
import asyncio

from dbus_next import BusType, DBusError, Message, MessageType, Variant
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, method


class WifiAgent(ServiceInterface):
    def __init__(self, service, password):
        super().__init__("net.connman.Agent")
        self.service, self.password = service, password

    @method()
    def RequestInput(self, service: 'o', fields: 'a{sv}') -> 'a{sv}':
        if service != self.service or "Passphrase" not in fields:
            raise DBusError("net.connman.Agent.Error.Canceled", "Autenticação Wi-Fi incompatível")
        return {"Passphrase": Variant("s", self.password)}

    @method()
    def ReportError(self, service: 'o', error: 's'):
        raise DBusError("net.connman.Agent.Error.Canceled", error)

    @method()
    def Cancel(self):
        pass

    @method()
    def Release(self):
        pass


def network(path, properties):
    def get(key, default=None):
        item = properties.get(key)
        return item.value if item is not None else default
    return {"id": path, "ssid": get("Name", ""), "signal": get("Strength", 0),
            "secured": any(item != "none" for item in get("Security", [])),
            "connected": get("State") in {"ready", "online"}, "saved": get("Favorite", False)}


class ConnmanWifi:
    @staticmethod
    async def _call(bus, path, interface, member, signature="", body=None):
        reply = await asyncio.wait_for(bus.call(Message(
            destination="net.connman", path=path, interface=interface, member=member,
            signature=signature, body=body or [],
        )), timeout=45)
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(str(reply.body[0]) if reply.body else reply.error_name)
        return reply.body

    async def _execute(self, action, password="", ssid=""):
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        registered = False
        agent_path = "/org/robotvasf/ser/wifi_agent"
        try:
            if action == "scan":
                await self._call(bus, "/net/connman/technology/wifi", "net.connman.Technology",
                                 "SetProperty", "sv", ["Powered", Variant("b", True)])
                await self._call(bus, "/net/connman/technology/wifi", "net.connman.Technology", "Scan")
            services = (await self._call(bus, "/", "net.connman.Manager", "GetServices"))[0]
            services = [(path, props) for path, props in services if props.get("Type") and props["Type"].value == "wifi"]
            networks = [network(path, props) for path, props in services]
            if action == "status":
                return "conectado" if any(item["connected"] for item in networks) else "desconectado"
            if action == "details":
                connected = next((item for item in networks if item["connected"]), None)
                return {"wifi": "conectado" if connected else "desconectado", "wifi_network": connected}
            if action == "scan":
                return networks
            if action == "connect":
                target = next((item for item in networks if item["ssid"] == ssid), None)
                if target is None:
                    raise ValueError("Rede Wi-Fi não encontrada; atualize a busca")
                if password or not target['saved']:
                    bus.export(agent_path, WifiAgent(target["id"], password))
                    await self._call(bus, "/", "net.connman.Manager", "RegisterAgent", "o", [agent_path])
                    registered = True
                await self._call(bus, target["id"], "net.connman.Service", "Connect")
            elif action == "disconnect":
                for item in networks:
                    if item["connected"]:
                        await self._call(bus, item["id"], "net.connman.Service", "Disconnect")
        finally:
            try:
                if registered:
                    await self._call(bus, "/", "net.connman.Manager", "UnregisterAgent", "o", [agent_path])
            finally:
                bus.disconnect()

    def execute(self, action, password="", ssid=""):
        try:
            return asyncio.run(self._execute(action, password, ssid))
        except (DBusError, asyncio.TimeoutError) as error:
            raise RuntimeError(f"ConnMan indisponível: {error}") from error
