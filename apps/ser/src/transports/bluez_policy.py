"""Política de um peer BLE e agente de pareamento do SER."""
import logging

from dbus_next import DBusError
from dbus_next.service import ServiceInterface, method

from transports.framing import SERVICE


LOGGER = logging.getLogger("uvicorn.error")


class ConnectionPolicy:
    def __init__(self):
        self.owner = None
        self.secured = False
        self.agent_released = False
        self.paired = set()

    def claim(self, peer):
        if self.owner is not None and self.owner != peer:
            raise DBusError("org.bluez.Error.Rejected", "SER ocupado por outro cliente")
        self.owner = peer

    def release(self, peer):
        if self.owner == peer:
            self.owner = None
            self.secured = False
            return True
        return False


class PairingAgent(ServiceInterface):
    def __init__(self, policy):
        super().__init__("org.bluez.Agent1")
        self.policy = policy

    @method()
    def Release(self):
        self.policy.agent_released = True

    @method()
    def RequestAuthorization(self, device: 'o'):
        LOGGER.info("SER BLE pedido de autorização do pareamento peer=%s", device)
        self.policy.claim(device)

    @method()
    def AuthorizeService(self, device: 'o', uuid: 's'):
        LOGGER.info("SER BLE autorização de serviço peer=%s uuid=%s", device, uuid)
        if uuid.lower() != SERVICE:
            raise DBusError("org.bluez.Error.Rejected", "Serviço Bluetooth não autorizado")
        self.policy.claim(device)

    @method()
    def RequestPinCode(self, device: 'o') -> 's':
        raise DBusError("org.bluez.Error.Rejected", "Pareamento legado não suportado")

    @method()
    def RequestPasskey(self, device: 'o') -> 'u':
        raise DBusError("org.bluez.Error.Rejected", "Use o pareamento BLE seguido do PIN do SER")

    @method()
    def RequestConfirmation(self, device: 'o', passkey: 'u'):
        LOGGER.warning("SER BLE recebeu confirmação numérica incompatível com agente NoInputNoOutput peer=%s", device)
        raise DBusError("org.bluez.Error.Rejected", "Confirmação numérica nativa não habilitada")

    @method()
    def Cancel(self):
        if not self.policy.secured:
            self.policy.owner = None


class ConnectionWatchdog:
    """Bound discovery and abandoned subscribed links, including stale BlueZ CCCDs."""
    def __init__(self):
        self.state = None
        self.since = 0.0

    def expired(self, peer, notifying, last_write, now, background_until=0.0):
        state = (peer, notifying)
        if state != self.state:
            self.state, self.since = state, now
        if peer is None:
            return False
        if notifying and now < background_until:
            return False
        # PIN entry lasts 120 s; allow background browser timers (up to 60 s).
        timeout = 180 if notifying else 30
        return now - max(self.since, last_write) >= timeout
