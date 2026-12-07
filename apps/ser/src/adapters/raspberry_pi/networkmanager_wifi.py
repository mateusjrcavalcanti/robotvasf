"""Wi-Fi do Raspberry Pi OS via NetworkManager/D-Bus; sem senha no argv."""
import asyncio
import re
import time
import uuid
from threading import Lock

from dbus_next import BusType, DBusError, Message, MessageType, Variant
from dbus_next.aio import MessageBus

NM = 'org.freedesktop.NetworkManager'
ROOT = '/org/freedesktop/NetworkManager'
PROPERTIES = 'org.freedesktop.DBus.Properties'


def access_point(path, props, active, saved):
    def get(key, default=None):
        return props[key].value if key in props else default
    name = bytes(get('Ssid', b'')).decode('utf-8', errors='replace')
    return {'id': path, 'ssid': name, 'signal': get('Strength', 0),
            'secured': bool(get('Flags', 0) & 1 or get('WpaFlags', 0) or get('RsnFlags', 0)),
            'connected': path == active, 'saved': name in saved}


class NetworkManagerWifi:
    def __init__(self):
        self._lock = Lock()
        self._cache = None
        self._updated = 0

    @staticmethod
    async def _call(bus, path, interface, member, signature='', body=None):
        reply = await asyncio.wait_for(bus.call(Message(destination=NM, path=path, interface=interface,
            member=member, signature=signature, body=body or [])), timeout=30)
        if reply.message_type == MessageType.ERROR:
            raise RuntimeError(str(reply.body[0]) if reply.body else reply.error_name)
        return reply.body

    async def _props(self, bus, path, interface):
        return (await self._call(bus, path, PROPERTIES, 'GetAll', 's', [interface]))[0]

    async def _execute(self, action, password='', ssid=''):
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            devices = (await self._call(bus, ROOT, NM, 'GetDevices'))[0]
            wireless = []
            for path in devices:
                props = await self._props(bus, path, NM + '.Device')
                if props['DeviceType'].value == 2:
                    wireless.append(path)
            if not wireless:
                raise RuntimeError('Interface Wi-Fi indisponível no NetworkManager')
            saved = set()
            saved_profiles = {}
            settings = ROOT + '/Settings'
            for connection in (await self._call(bus, settings, NM + '.Settings', 'ListConnections'))[0]:
                profile = (await self._call(bus, connection, NM + '.Settings.Connection', 'GetSettings'))[0]
                name = profile.get('802-11-wireless', {}).get('ssid')
                if name:
                    saved_name = bytes(name.value).decode('utf-8', errors='replace')
                    saved.add(saved_name)
                    saved_profiles[saved_name] = connection
            networks, locations = [], {}
            for device in wireless:
                props = await self._props(bus, device, NM + '.Device.Wireless')
                if action == 'scan':
                    previous = props.get('LastScan')
                    await self._call(bus, device, NM + '.Device.Wireless', 'RequestScan', 'a{sv}', [{}])
                    for _ in range(20):
                        await asyncio.sleep(.25)
                        fresh = await self._props(bus, device, NM + '.Device.Wireless')
                        if previous is None or fresh.get('LastScan').value != previous.value:
                            props = fresh
                            break
                active = props['ActiveAccessPoint'].value
                for path in (await self._call(bus, device, NM + '.Device.Wireless', 'GetAllAccessPoints'))[0]:
                    ap = await self._props(bus, path, NM + '.AccessPoint')
                    item = access_point(path, ap, active, saved)
                    if item['ssid']:
                        networks.append(item)
                        locations[path] = device, ap
            if action in ('scan', 'details', 'status'):
                if action == 'scan':
                    return sorted(networks, key=lambda item: (not item['connected'], -item['signal']))
                connected = next((item for item in networks if item['connected']), None)
                status = 'conectado' if connected else 'desconectado'
                return status if action == 'status' else {'wifi': status, 'wifi_network': connected}
            if action == 'connect':
                matches = sorted((item for item in networks if item['ssid'] == ssid), key=lambda item: -item['signal'])
                if not matches:
                    raise ValueError('Rede Wi-Fi não encontrada; atualize a busca')
                selected = matches[0]
                if selected['connected']:
                    return
                device, ap = locations[selected['id']]
                if not password and ssid in saved_profiles:
                    activated = await self._call(bus, ROOT, NM, 'ActivateConnection', 'ooo',
                                                 [saved_profiles[ssid], device, selected['id']])
                else:
                    profile = {'connection': {'id': Variant('s', ssid), 'uuid': Variant('s', str(uuid.uuid4())),
                        'type': Variant('s', '802-11-wireless'), 'autoconnect': Variant('b', True)},
                        '802-11-wireless': {'ssid': ap['Ssid'], 'mode': Variant('s', 'infrastructure')}}
                    if selected['secured']:
                        flags = ap.get('RsnFlags', Variant('u', 0)).value | ap.get('WpaFlags', Variant('u', 0)).value
                        if not flags & (0x100 | 0x400):
                            raise ValueError('Este tipo de autenticação Wi-Fi ainda não é suportado')
                        method = 'sae' if flags & 0x400 and not flags & 0x100 else 'wpa-psk'
                        if method == 'wpa-psk' and not (8 <= len(password) <= 63 or re.fullmatch('[0-9a-fA-F]{64}', password)):
                            raise ValueError('Senha WPA deve ter 8–63 caracteres ou 64 dígitos hexadecimais')
                        profile['802-11-wireless-security'] = {'key-mgmt': Variant('s', method), 'psk': Variant('s', password)}
                    activated = await self._call(bus, ROOT, NM, 'AddAndActivateConnection', 'a{sa{sv}}oo', [profile, device, selected['id']])
                for _ in range(30):
                    state = (await self._props(bus, activated[-1], NM + '.Connection.Active'))['State'].value
                    if state == 2:
                        return
                    if state == 4:
                        raise RuntimeError('NetworkManager não conseguiu ativar a rede')
                    await asyncio.sleep(1)
                raise RuntimeError('Tempo de conexão Wi-Fi esgotado')
            elif action == 'disconnect':
                for device in wireless:
                    await self._call(bus, device, NM + '.Device', 'Disconnect')
            else:
                raise ValueError('Ação Wi-Fi desconhecida')
        finally:
            bus.disconnect()

    def execute(self, action, password='', ssid=''):
        with self._lock:
            if action == 'details' and self._cache is not None and time.monotonic() - self._updated < 2:
                return self._cache
            try:
                result = asyncio.run(self._execute(action, password, ssid))
            except (DBusError, asyncio.TimeoutError) as error:
                raise RuntimeError(f'NetworkManager indisponível: {error}') from error
            if action == 'details':
                self._cache, self._updated = result, time.monotonic()
            elif action in ('connect', 'disconnect'):
                self._cache = None
            return result
