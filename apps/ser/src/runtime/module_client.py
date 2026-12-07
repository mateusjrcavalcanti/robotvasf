"""Synchronous facade for the sole modules process; no client opens SPI."""
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time


def module_socket():
    configured = os.environ.get('ROBOTVASF_SER_MODULE_SOCKET')
    if configured:
        return Path(configured)
    core = os.environ.get('ROBOTVASF_SER_CORE_SOCKET')
    if core:
        return Path(core).with_name('modules.sock')
    user_runtime = Path(f'/run/user/{os.getuid()}')
    fallback = str(user_runtime) if user_runtime.is_dir() else f'/tmp/robotvasf-ser-{os.getuid()}'
    directory = Path(os.environ.get('XDG_RUNTIME_DIR', fallback))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory / 'robotvasf-ser-modules.sock'


def call(path, method, body=None, timeout=5, generation=None):
    identifier = secrets.token_hex(12)
    message = {'protocol': 1, 'request_id': identifier, 'target': 'modules', 'method': method,
               'deadline_ms': min(30000, max(100, int(timeout*1000)-100)), 'body': body or {}}
    if generation is not None: message['generation']=generation
    wire = json.dumps(message, separators=(',', ':')).encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout)
        connection.connect(str(path))
        connection.sendall(struct.pack('>I', len(wire)) + wire)
        def exact(size):
            data = bytearray()
            while len(data) < size:
                part = connection.recv(size-len(data))
                if not part:
                    raise OSError('Serviço de módulos desconectou')
                data.extend(part)
            return bytes(data)
        size = int.from_bytes(exact(4), 'big')
        if not 0 < size <= 65536:
            raise ValueError('Resposta de módulos excede o limite')
        reply = json.loads(exact(size))
    if reply.get('request_id') != identifier:
        raise ValueError('Resposta de módulos divergente')
    if not reply.get('ok'):
        raise ValueError((reply.get('error') or {}).get('message', 'Falha no serviço de módulos'))
    return reply.get('body', {})


class ModuleClient:
    motion_notifications = True
    def __init__(self, path=None, *, start=True):
        self.path = Path(path) if path else module_socket()
        self.client_id = secrets.token_hex(12)
        self.cancel = threading.Event()
        self._closed = threading.Event()
        self._condition = threading.Condition()
        self._events = {}
        self._reader = None
        self._failure = None
        self._resources = []
        self._cursor = 0
        self._execution = None
        self._generation = None
        if start:
            self._ensure()
        self._generation = self._call('client.open', {'pid': os.getpid()})['generation']

    def _ensure(self):
        try:
            call(self.path, 'ping', timeout=1)
            return
        except (OSError, ValueError):
            pass
        log_dir = Path(os.environ.get('ROBOTVASF_SER_ASSETS', '/tmp/robotvasf-ser/assets')).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])}
        with open(log_dir / 'module-service.log', 'ab') as log:
            subprocess.Popen([sys.executable, '-m', 'runtime.module_service', str(self.path)],
                             env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                call(self.path, 'ping', timeout=.5)
                return
            except (OSError, ValueError):
                time.sleep(.03)
        raise OSError('Proprietário do SPI não iniciou; consulte module-service.log')

    def _call(self, method, body=None, timeout=5):
        return call(self.path, method, {'client': self.client_id, **(body or {})}, timeout, self._generation)

    def inventory(self):
        return self._call('inventory')['modules']

    def readings(self, address):
        return self._call('readings', {'address': address})['reading']

    def diagnostics(self):
        return self._call('diagnostics')['errors']

    def timing_status(self):
        return self._call('diagnostics')

    def subscribe(self, address, rule):
        token = secrets.token_hex(12)
        with self._condition:
            self._events[token] = []
        try:
            self._call('subscribe', {'token':token, 'address': address, 'rule': rule})
        except Exception:
            self._events.pop(token,None)
            raise
        self._start_reader()
        return token

    def unsubscribe(self, token):
        try:
            self._call('unsubscribe', {'token': token})
        finally:
            with self._condition:
                self._events.pop(token, None)

    def has_event(self, token):
        with self._condition:
            if self._failure:
                raise ValueError(self._failure)
            return bool(self._events.get(token))

    def next_event(self, token):
        with self._condition:
            if self._failure:
                raise ValueError(self._failure)
            events = self._events.get(token, [])
            return events.pop(0) if events else None

    def _receive_events(self):
        while not self._closed.is_set():
            try:
                result = self._call('events', {'after': self._cursor}, timeout=3)
                self._cursor = max(self._cursor,result['cursor'])
                with self._condition:
                    for event in result.get('events', []):
                        if event.get('kind','').startswith('motion.') and event.get('owner')==self._execution:
                            if len(self._resources)>=128: raise ValueError('Fila de movimentos saturada')
                            self._resources.append(event)
                        queue = self._events.get(event.get('token'))
                        if queue is not None:
                            if len(queue) >= 32:
                                raise ValueError('Fila de eventos do consumidor saturada')
                            queue.append(event)
                    self._condition.notify_all()
            except (OSError, ValueError) as error:
                with self._condition:
                    self._failure = str(error)
                    self._condition.notify_all()
                return

    def resource_events(self):
        with self._condition:
            if self._failure: raise ValueError(self._failure)
            result,self._resources=self._resources,[]
            return result

    def _start_reader(self):
        if self._reader is None or not self._reader.is_alive():
            self._reader=threading.Thread(target=self._receive_events,daemon=True,name='ser-module-events')
            self._reader.start()

    def begin_execution(self, execution_id):
        self.cancel.clear()
        with self._condition:
            self._failure=None; self._resources=[]
        reply = self._call('execution.begin', {'execution_id': execution_id})
        self._execution=reply['owner']; self._cursor=reply['cursor']
        self._start_reader()

    def renew_execution(self):
        if self._execution is not None and not self.cancel.is_set():
            self._call('execution.renew', {'owner': self._execution})

    def end_execution(self):
        if self._execution is not None:
            owner, self._execution = self._execution, None
            self._call('execution.end', {'owner': owner})

    def move_steps(self, address, steps, speed=250, acceleration=500):
        manual=self._execution is None
        if manual: self.begin_execution(0)
        try: return self._move_steps(address,steps,speed,acceleration)
        finally:
            if manual: self.end_execution()

    def _move_steps(self,address,steps,speed,acceleration):
        command = self.start_motion(address, mode='steps', value=steps, speed=speed, acceleration=acceleration)
        with self._condition:
            while True:
                if self.cancel.is_set():
                    self.stop_stepper(address)
                    raise ValueError('Motor interrompido')
                status = self._call('motion.status', {'address': address, 'command': command})
                if status.get('error'):
                    raise ValueError(status['error'])
                if status['completed']:
                    return status['position']
                self.renew_execution()
                self._condition.wait(.1)

    def start_motion(self, address, *, mode, value=0, speed=250, acceleration=500, duration=0):
        return self._call('motion.start', {'address': address, 'owner': self._execution,
                                         'mode': mode, 'value': value, 'speed': speed,
                                         'acceleration': acceleration, 'duration': duration})['command']

    def stop_stepper(self, address):
        self._call('motion.stop', {'address': address})

    def position_servo(self, address, degrees):
        self._call('servo.position', {'address': address, 'degrees': degrees})

    def close(self):
        if self._closed.is_set():
            return
        self._closed.set()
        try:
            self._call('client.close')
        except (OSError, ValueError):
            pass
        if self._reader is not None:
            self._reader.join(3)
