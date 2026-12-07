"""Five-wire addressed SPI v4; no CS, one owner and bounded reply windows."""
import math
import fcntl
import os
import secrets
from pathlib import Path
import struct
import time
from runtime.timing import Timings
from threading import Event, Lock, Thread, current_thread
from dataclasses import asdict, replace

from adapters.contracts import ModuleUnavailable
from adapters.raspberry_pi.spi_priority import SpiPriority
from runtime.modules.catalog import CATALOG, CAPABILITY_BITS, SPI_PROTOCOL_VERSION, module_at


from adapters.raspberry_pi.spi_codec import encode, decode, HEADER


class SpiModules:
    def __init__(self, bus: int = 0, device: int = 0, *, discover=True, speed_hz=None):
        import spidev
        owner_path=Path('/tmp') / f'robotvasf-spi-{os.getuid()}-{bus}-{device}.owner'
        self._exclusive_owner=os.fdopen(os.open(owner_path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'r+b')
        try: fcntl.flock(self._exclusive_owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            self._exclusive_owner.close()
            raise OSError('SPI já pertence ao serviço de módulos; use o cliente IPC')
        self._spi = spidev.SpiDev()
        self._spi.open(bus, device)
        self._spi.no_cs = True
        self._spi.mode = 0
        self.speed_hz = int(os.environ.get('ROBOTVASF_SER_SPI_HZ', '10000')) if speed_hz is None else speed_hz
        if type(self.speed_hz) is not int or not 10000 <= self.speed_hz <= 100000:
            self._spi.close()
            raise ValueError('Clock SPI deve estar entre 10000 e 100000 Hz; validar fisicamente antes de elevar')
        self._spi.max_speed_hz = self.speed_hz
        self._sequence = 0
        self._session = secrets.randbits(32)
        lock_path = Path('/tmp') / f'robotvasf-spi-{os.getuid()}-{bus}-{device}.lock'
        self._bus_owner = os.fdopen(os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'r+b')
        self.transport_metrics = {'transactions': 0, 'retries': 0, 'failures': 0, 'probe_absent': 0, 'probe_retries': 0, 'last_ms': 0.0}
        self._lock = SpiPriority()
        self.cancel = Event()
        self._cache_lock = Lock()
        self._present = {}
        self._misses = {}
        self._last_probe = {}
        self._last_seen = {}
        self._backoff = {}
        self._boots = {}
        self.timings = Timings()
        self._errors = {}
        self._closed = Event()
        self._addresses = [address for first, last, *_ in CATALOG for address in range(first, last + 1)]
        self._scanner = Thread(target=self._discover, daemon=True, name="ser-spi-discovery")
        if discover:
            self._scanner.start()

    def close(self):
        self._closed.set()
        if self._scanner.is_alive():
            self._scanner.join(1)
        with self._lock.hold(0):
            self._spi.close()
            self._bus_owner.close()
            self._exclusive_owner.close()

    def transfer(self, address: int, function: int, data: bytes = b"") -> bytes:
        capabilities = module_at(address).capabilities
        queued = time.monotonic()
        priority = 0 if function in (111, 112, 114) or function == 100 and 'infravermelho' in capabilities else 1 if function in (110, 113, 120, 121, 122) else 2 if function == 100 else 3
        with self._lock.hold(priority):
            self.timings.observe("spi.queue", (time.monotonic()-queued)*1000)
            # The file lock covers the entire request/reply/retry, across processes.
            fcntl.flock(self._bus_owner, fcntl.LOCK_EX)
            try:
                self._sequence = self._sequence % 65535 + 1
                request = encode(address, function, data, sequence=self._sequence, session=self._session)
                if function == 254:
                    payload_size = 14
                elif function == 100:
                    payload_size = 17 if 'ambiental' in capabilities else 8 if 'motor_de_passo' in capabilities else 1
                elif function == 113:
                    payload_size = 3
                else:
                    payload_size = 1
                probing_unknown = current_thread() is getattr(self, '_scanner', None) and address not in self._present
                started = time.monotonic()
                for attempt in range(2):
                    try:
                        # Each phase starts with an idle delimiter. A repeated
                        # command uses identical bytes; v3 firmware deduplicates it.
                        time.sleep(.0015)
                        self._spi.max_speed_hz = self.speed_hz
                        self._spi.xfer2(list(request))
                        time.sleep(.003)
                        if function == 121:
                            header = bytes(self._spi.xfer2([0]*HEADER))
                            if header[:2] != b'\x5a\xa5' or header[11] > 28:
                                raise ModuleUnavailable('Cabeçalho de evento SPI inválido')
                            response = header + bytes(self._spi.xfer2([0]*(header[11]+2)))
                        else:
                            response = bytes(self._spi.xfer2([0] * (HEADER + payload_size + 2)))
                        result = decode(response, address, function, sequence=self._sequence, session=self._session)
                    except (OSError, ModuleUnavailable):
                        if attempt:
                            metric = 'probe_absent' if probing_unknown else 'failures'
                            self.transport_metrics[metric] = self.transport_metrics.get(metric, 0) + 1
                            raise
                        metric = 'probe_retries' if probing_unknown else 'retries'
                        self.transport_metrics[metric] = self.transport_metrics.get(metric, 0) + 1
                        continue
                    self.transport_metrics['transactions'] += 1
                    self.transport_metrics['last_ms'] = (time.monotonic() - started) * 1000
                    self.timings.observe('spi.wire', self.transport_metrics['last_ms'])
                    self._last_seen[address] = time.monotonic()
                    return result
            finally:
                fcntl.flock(self._bus_owner, fcntl.LOCK_UN)

    def _discover(self):
        cursor = 0
        priority = 0
        while not self._closed.is_set():
            now = time.monotonic()
            with self._cache_lock:
                due = [address for address in self._present if now - max(self._last_probe.get(address, 0), self._last_seen.get(address, 0)) >= 3]
            if due and priority < 2:
                address = min(due, key=lambda item: self._last_probe.get(item, 0))
                priority += 1
            else:
                address = self._addresses[cursor]
                cursor = (cursor + 1) % len(self._addresses)
                priority = 0
            if now < self._backoff.get(address, 0) or now-max(self._last_probe.get(address, 0),self._last_seen.get(address,0)) < 3:
                self._closed.wait(.02)
                continue
            try:
                module = self.describe(address)
                with self._cache_lock:
                    self._present[address] = module
                    self._misses[address] = 0
                    self._backoff.pop(address, None)
                    self._errors.pop(address, None)
            except (OSError, ValueError, ModuleUnavailable) as error:
                with self._cache_lock:
                    self._misses[address] = self._misses.get(address, 0) + 1
                    self._backoff[address] = now + min(30, .5 * 2**min(self._misses[address],6))
                    if address in self._present:
                        self._errors[address] = str(error)
                        if self._misses[address] >= 2:
                            self._present.pop(address, None)
            finally:
                self._last_probe[address] = time.monotonic()
            self._closed.wait(.01)

    def describe(self, address):
        definition = module_at(address)
        data = self.transfer(address, 254)
        mask = sum(CAPABILITY_BITS[capability] for capability in definition.capabilities)
        if len(data) != 14 or data[:4] != bytes([definition.type_id, SPI_PROTOCOL_VERSION, mask, definition.infrared_channels]):
            raise ModuleUnavailable(f"Descritor/versão SPI incompatível em 0x{address:02X}; atualize o firmware")
        if data[4:10] in {bytes(6), bytes([255]) * 6}:
            raise ModuleUnavailable("Identidade do módulo SPI inválida")
        self._boots[address] = int.from_bytes(data[10:14], "big")
        return replace(definition, uid=data[4:10].hex())

    def inventory(self):
        with self._cache_lock:
            return [asdict(self._present[address]) for address in sorted(self._present)]

    def diagnostics(self):
        with self._cache_lock:
            return dict(self._errors)

    def readings(self, address):
        return self.decode_reading(address, self.transfer(address, 100))

    def decode_reading(self, address, data):
        module = module_at(address)
        environmental = 'ambiental' in module.capabilities
        stepper = 'motor_de_passo' in module.capabilities
        expected = 17 if environmental else 8 if stepper else 1
        if len(data) != expected:
            raise ModuleUnavailable('Formato de leitura SPI v4 incompatível; atualize o firmware')
        temperature, humidity, light = struct.unpack('>fff', data[:12]) if environmental else (None, None, None)
        flags = data[14] if environmental else 0
        return {
            'temperature_c': temperature if flags & 1 and math.isfinite(temperature) else None,
            'humidity_percent': humidity if flags & 1 and math.isfinite(humidity) else None,
            'light_percent': light if flags & 2 and math.isfinite(light) else None,
            'light_raw': int.from_bytes(data[15:17], 'big') if environmental and flags & 2 else None,
            'infrared': [bool(data[0] & (1 << channel)) for channel in range(module.infrared_channels)],
            'step_position': struct.unpack('>i', data[:4])[0] if stepper else None,
            'stepper_energized': bool(data[4] & 2) if stepper else False,
            'stepper_running': bool(data[4] & 1) if stepper else False,
            'motion_command': int.from_bytes(data[5:7], 'big') if stepper else None,
            'motion_reason': data[7] if stepper else None,
            'servo_degrees': data[0] if 'servomotor' in module.capabilities and data[0] != 255 else None,
            'sample_age_seconds': float(int.from_bytes(data[12:14], 'big')) if environmental and flags & 1 else None,
        }

    def _action(self, address, function, data=b""):
        if self.transfer(address, function, data) != b"\0":
            raise ValueError("Módulo rejeitou o comando")

    def configure_subscription(self, address, identifier, rule):
        data=struct.pack('>BBBBBffHI',identifier,rule['sensor'],rule.get('compare',0),rule.get('edge',0),
                         int(rule.get('initial',True)),float(rule.get('threshold',0)),float(rule.get('hysteresis',0)),
                         int(rule.get('stable_ms',0)),int(rule.get('interval_ms',50)))
        self._action(address,120,data)

    def remove_subscription(self,address,identifier):
        self._action(address,122,bytes([identifier]))

    def poll_event(self,address,ack=0):
        data=self.transfer(address,121,struct.pack('>H',ack))
        if len(data)==1:
            if data[0]&2: raise ModuleUnavailable('Fila de eventos do módulo saturada')
            return {'active':bool(data[0]&1)}
        if len(data)<12: raise ModuleUnavailable('Evento SPI truncado')
        if data[2]&128: raise ModuleUnavailable('Fila de eventos do módulo saturada')
        return {'sequence':int.from_bytes(data[:2],'big'),'subscription':data[2],
                'boot':int.from_bytes(data[3:7],'big'),'captured_ms':int.from_bytes(data[7:11],'big'),
                'reading':self.decode_reading(address,data[11:])}

    def start_motion(self,address,*,mode,value=0,speed=250,acceleration=500,duration=0,owner,lease_ms=1000):
        modes={'steps':0,'timed':1,'continuous':2}
        data=struct.pack('>BiIHHHI',modes[mode],int(value),int(duration*1000),int(speed),int(acceleration),lease_ms,owner)
        reply=self.transfer(address,113,data)
        if len(reply)!=3 or reply[0]: raise ValueError('Motor rejeitou o movimento')
        return int.from_bytes(reply[1:],'big')

    def renew_motion(self,address,owner,command,lease_ms=1000):
        self._action(address,114,struct.pack('>IHH',owner,command,lease_ms))

    def stop_stepper(self, address: int) -> None:
        if "motor_de_passo" not in module_at(address).capabilities:
            raise ModuleUnavailable(address)
        self._action(address, 111)

    def position_servo(self, address: int, degrees: int) -> None:
        if type(degrees) is not int or not 0 <= degrees <= 180:
            raise ValueError("Ângulo fora de 0 a 180 graus")
        if "servomotor" not in module_at(address).capabilities:
            raise ModuleUnavailable(address)
        self._action(address, 112, bytes([degrees]))
