import asyncio
from collections import OrderedDict
import hashlib
import json
import base64
import binascii
import logging
import socket
import subprocess
import time

from runtime.executor import Program
from runtime.program import PROGRAM_VERSION, MAX_PROGRAM_DEPTH, MAX_PROGRAM_NODES
from transports.framing import Receiver, frames, MAX_MESSAGE_BYTES, MAX_FRAGMENTS, FRAGMENT_TIMEOUT
from transports.pairing import pairing
from transports.outbound import OutboundQueue
from runtime.device_settings import settings
from runtime.metrics import metrics
from runtime.projects import ProjectStore


class SerSession:
    def __init__(self, executor, modules, connectivity=None, native=None):
        self.executor = executor
        self.modules = modules
        self.connectivity = connectivity
        self.native = native
        self.receiver = Receiver()
        self.ready = False
        self.peer = None
        self.sequence = 0
        self.events = OutboundQueue(maxsize=128)
        self.frame_bytes = 20
        self.multiplex = False
        self.transfer_until = 0.0
        self.background_until = 0.0
        self.execution = None
        self.replies = OrderedDict()
        self.generation = 0
        self.highest_identifier = 0
        self.asset_upload = None
        self.project_upload = None
        self.projects = ProjectStore(executor.assets.root)
        self.disconnected = asyncio.Event()
        self.data_publish_lock = asyncio.Lock()
        self.execution_publish_lock = asyncio.Lock()
        self._published_terminal = None
        self._last_info = float("-inf")
        self._info_cache = {}
        self._info_lock = asyncio.Lock()

    def _vision_capabilities(self):
        if not self.native:
            return None
        if hasattr(self.native, "camera_capabilities"):
            return self.native.camera_capabilities()
        if hasattr(self.native, "camera_status"):
            return self.native.camera_status()
        return None

    def pack(self, message):
        self.sequence = self.sequence % 65535 + 1
        return frames({"version": 1, **message}, self.sequence, self.frame_bytes)

    async def run_program(self, program_id, execution_id):
        try:
            await asyncio.to_thread(self.executor.execute_reserved, execution_id)
            result = {"type": "execution." + str(self.executor.status()["status"])}
            if self.executor.status()["error"]:
                result["message"] = self.executor.status()["error"]
        except Exception as error:
            state = self.executor.status()["status"]
            result = {"type": "execution.cancelled"} if state == "cancelled" else \
                     {"type": "execution.failed", "message": str(error)}
        await self._publish_execution_terminal(program_id, execution_id, result)

    async def _publish_execution_terminal(self, program_id, execution_id, result):
        if result.get('type') not in {'execution.completed', 'execution.cancelled', 'execution.failed'}:
            return
        async with self.execution_publish_lock:
            generation = self.generation
            key = (execution_id, result['type'])
            if not self.ready or self._published_terminal == key or self.executor.status().get('id') != execution_id:
                return
            await self.publish_data()
            if self.ready and generation == self.generation:
                await self.events.put(self.pack({'reply_to': None, 'program_id': program_id,
                                                'execution_id': execution_id, **result}))
                self._published_terminal = key
                logging.getLogger('uvicorn.error').info(
                    'SER BLE término publicado: execution_id=%s type=%s generation=%s', execution_id, result['type'], generation)

    async def publish_execution_status(self):
        # Execution belongs to the device, not to the connection that started it.
        # A newly authorized session must also observe completion of an adopted run.
        state = self.executor.status()
        if state.get('id') is None:
            return
        result = {'type': 'execution.' + str(state.get('status'))}
        if state.get('error'):
            result['message'] = state['error']
        await self._publish_execution_terminal(state.get('program_id'), state['id'], result)

    async def publish_data(self):
        generation = self.generation
        async with self.data_publish_lock:
            for item in self.executor.data.drain():
                if not self.ready or generation != self.generation:
                    return
                await self.events.put(self.pack({"reply_to": None, "type": "execution.data", **item}))

    def _read_module(self, address):
        samples = getattr(self.executor, '_samples', None)
        acquire = lambda: self.modules.readings(address)
        return samples.read(('module', address), acquire) if samples else acquire()

    def _read_orientation(self):
        if not self.native:
            raise ValueError('IMU não configurada')
        samples = getattr(self.executor, '_samples', None)
        return samples.read('imu', self.native.orientation) if samples else self.native.orientation()

    async def module_readings(self, inventory):
        readings = []
        for module in inventory[:32]:
            try:
                value = await asyncio.to_thread(self._read_module, module['address'])
                readings.append({'address': module['address'], 'name': module['name'], 'values': value,
                                 'units': {'temperature_c': '°C', 'humidity_percent': '%', 'light_percent': '%', 'sample_age_seconds': 's'}})
            except (OSError, ValueError, LookupError) as error:
                readings.append({'address': module['address'], 'name': module['name'], 'error': str(error)[:120]})
        return readings

    async def device_info(self, include_readings=False):
        requested = time.monotonic()
        async with self._info_lock:
            # Share a collection that finished while this request was waiting.
            result = dict(self._info_cache) if self._info_cache and self._last_info >= requested else dict(await self._collect_device_info())
        if include_readings:
            result['readings'] = await self.module_readings(result.get('modules', []))
            result['timestamp'] = time.time()
        return result

    async def _collect_device_info(self):
        async def safe(function, fallback):
            try:
                return await asyncio.to_thread(function)
            except (OSError, ValueError, LookupError, RuntimeError, subprocess.SubprocessError):
                return fallback
        network, snapshot, system, modules = await asyncio.gather(
            safe(self.connectivity.status, {'wifi': 'indisponível'}) if self.connectivity else asyncio.sleep(0, result={}),
            safe(settings.snapshot, {'name': settings.name(), 'hostname': settings.hostname(), 'volume': None}),
            safe(metrics.read, {}), safe(self.modules.inventory, []) if self.modules else asyncio.sleep(0, result=[]))
        orientation, orientation_error = None, None
        try:
            orientation = await asyncio.to_thread(self._read_orientation)
        except (OSError, ValueError, LookupError, RuntimeError) as error:
            orientation_error = str(error)[:120]
        try:
            vision = self._vision_capabilities()
        except (OSError, ValueError, LookupError, RuntimeError) as error:
            vision = {'available': False, 'active_mode': None, 'loading': False, 'installed_modes': [], 'error': str(error)[:120]}
        audio = await safe(self.native.audio_devices, {}) if self.native and not hasattr(self.native, 'availability') and hasattr(self.native, 'audio_devices') else {}
        from runtime.native_status import build_native_status
        if self.native and hasattr(self.native, 'availability'):
            native_devices = await safe(lambda: self.native.availability(read_orientation=self._read_orientation), {})
        else:
            native_devices = build_native_status(orientation, orientation_error, vision, audio)
        result = {'settings': snapshot, 'metrics': system, 'network': network, 'ip': self._ip(),
                  'modules': modules[:32], 'orientation': orientation, 'orientation_error': orientation_error,
                  'native_devices': native_devices}
        if vision is not None:
            result['vision'] = vision
        self._info_cache = result
        self._last_info = time.monotonic()
        return result

    async def initial_state(self):
        snapshot = await self.device_info(include_readings=True)
        result = {'initial_state': True, **snapshot, 'execution': self.executor.status()}
        # Preserve the mandatory state even with a larger future inventory;
        # remaining readings arrive through the bounded telemetry stream.
        while result.get('readings') and len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_MESSAGE_BYTES - 2500:
            result['readings'].pop()
        return result

    def telemetry_paused(self):
        return time.monotonic() < self.transfer_until

    async def poll_state(self, now=None):
        """Bounded shared telemetry, independent of which touchscreen/dialog is open."""
        if not self.ready or self.telemetry_paused() or getattr(self, "transport_busy", False) or self.receiver.parts:
            return
        now = time.monotonic() if now is None else now
        generation = self.generation
        if getattr(self, '_telemetry_generation', None) != generation:
            self._telemetry_generation = generation
            self._previous_inventory = self._previous_orientation = self._previous_readings = self._previous_vision = None
            self._last_inventory = self._last_orientation = self._last_readings = self._last_metrics = float('-inf')
            self._last_readings_full = float('-inf')
            self._sent_info = {}
            self._last_native_status = float('-inf')
            self._previous_native_status = None
        def emit(message):
            if not self.ready or self.generation != generation or self.telemetry_paused() or self.events.qsize() >= 8:
                return False
            self.events.put_nowait(self.pack({'reply_to': None, **message}))
            return True
        if self.native and hasattr(self.native, 'availability') and now - self._last_native_status >= 5:
            self._last_native_status = now
            native_devices = await asyncio.to_thread(self.native.availability, self._read_orientation)
            if isinstance(native_devices, dict) and native_devices != self._previous_native_status and emit({'type': 'device.changed', 'info': {'native_devices': native_devices}}):
                self._previous_native_status = native_devices
        running = self.executor.status().get('status') == 'running'
        if now - self._last_inventory >= 1:
            self._last_inventory = now
            try:
                inventory = await asyncio.to_thread(self.modules.inventory) if self.modules else []
            except (OSError, ValueError, LookupError):
                inventory = []
            if inventory != self._previous_inventory and emit({'type': 'modules', 'modules': inventory[:32]}):
                self._previous_inventory = inventory
        inventory = self._previous_inventory or []
        if self.native and now - self._last_orientation >= 2 and self.events.qsize() < 8:
            self._last_orientation = now
            try:
                orientation = {'orientation': await asyncio.to_thread(self._read_orientation), 'orientation_error': None}
            except (OSError, ValueError, LookupError, RuntimeError) as error:
                orientation = {'orientation': None, 'orientation_error': str(error)[:120]}
            if orientation != self._previous_orientation and emit({'type': 'orientation.changed', **orientation}):
                self._previous_orientation = orientation
        if now - self._last_metrics >= (5 if running else 2) and self.events.qsize() < 8:
            self._last_metrics = now
            current_metrics = await asyncio.to_thread(metrics.read)
            if self._sent_info.get('metrics') != current_metrics and emit({'type': 'device.changed', 'info': {'metrics': current_metrics}}):
                self._sent_info['metrics'] = current_metrics
            try:
                vision = self._vision_capabilities()
            except (OSError, ValueError, LookupError, RuntimeError) as error:
                vision = {'available': False, 'active_mode': None, 'loading': False, 'installed_modes': [], 'error': str(error)[:120]}
            if isinstance(vision, dict):
                # Publish capability/model changes, not a large payload per frame.
                compact = {key: value for key, value in vision.items() if key in ('available', 'active_mode', 'loading', 'installed_modes', 'implemented_modes', 'ready_modes', 'mode_status', 'error')}
                if compact != self._previous_vision and emit({'type': 'device.changed', 'info': {'vision': compact}}):
                    self._previous_vision = compact
        if now - self._last_info >= (30 if running else 10) and self.events.qsize() < 8:
            current = await self.device_info()
            # Modules and IMU have their own event channels; avoid duplicating them.
            patch = {key: value for key, value in current.items() if key not in ('modules', 'orientation', 'orientation_error', 'metrics', 'readings', 'timestamp') and self._sent_info.get(key) != value}
            if patch and emit({'type': 'device.changed', 'info': patch}):
                self._sent_info.update(patch)
        interval = max(5 if running else 2, len(inventory) * .25)
        if now - self._last_readings >= interval and self.events.qsize() < 8:
            self._last_readings = now
            readings = await self.module_readings(inventory)
            comparable = [{**item, 'values': {key: value for key, value in item.get('values', {}).items() if key != 'sample_age_seconds'}} for item in readings]
            full = self._previous_readings is None or now - self._last_readings_full >= 8
            previous = {item['address']: item for item in self._previous_readings or []}
            changed = [reading for reading, comparison in zip(readings, comparable) if previous.get(reading['address']) != comparison]
            if (full or changed) and emit({'type': 'sensor.readings', 'timestamp': time.time(), 'partial': not full, 'readings': readings if full else changed}):
                self._previous_readings = comparable
                if full:
                    self._last_readings_full = now

    async def monitor(self):
        while True:
            transfer, received, total = self.receiver.transfer, len(self.receiver.parts), self.receiver.count
            if self.receiver.expire():
                logging.getLogger('uvicorn.error').warning('SER BLE transferência expirada (transferência=%s, fragmentos=%s/%s)', transfer, received, total)
                await self.events.put(self.pack({'reply_to': None, 'type': 'protocol.error', 'message': 'Transferência expirada'}))
            if self.ready:
                await self.publish_execution_status()
                await self.publish_data()
                try:
                    await self.poll_state()
                except (OSError, ValueError, LookupError, RuntimeError, subprocess.SubprocessError):
                    logging.getLogger('uvicorn.error').exception('Falha temporária na atualização de estado do SER')
            await asyncio.sleep(.2)

    async def close(self):
        self.disconnect()

    def disconnect(self):
        self.disconnected.set()
        if self.asset_upload is not None:
            self.asset_upload.abort()
            self.asset_upload = None
        if self.project_upload is not None:
            self.project_upload.abort()
            self.project_upload = None
        self.generation += 1
        self._published_terminal = None
        self.ready = False
        self.frame_bytes = 20
        self.multiplex = False
        self.transfer_until = 0.0
        self.background_until = 0.0
        self._last_info = float("-inf")
        self._info_cache = {}
        self.receiver.reset()
        pairing.clear(self)
        self.peer = None
        self.replies.clear()
        self.highest_identifier = 0
        while not self.events.empty():
            self.events.get_nowait()

    async def write(self, value: bytes) -> list[bytes]:
        generation = self.generation
        if self.telemetry_paused():
            self.transfer_until = time.monotonic() + 30
        try:
            message = self.receiver.accept(value)
        except (ValueError, UnicodeError) as error:
            return self.pack({"reply_to": None, "type": "protocol.error", "message": str(error)})
        if message is None:
            return []
        identifier = message.get("id")
        if message.get("type") == "hello" and identifier == 1 and self.ready:
            # Uma nova página SPW reinicia a sequência de comandos mesmo quando
            # o BlueZ ainda mantém a conexão física com o mesmo computador.
            self.replies.clear()
            self.highest_identifier = 0
        fingerprint = hashlib.sha256(json.dumps(message, sort_keys=True).encode()).digest()
        if type(identifier) is int and identifier in self.replies:
            previous, reply = self.replies[identifier]
            if previous == fingerprint:
                return reply
            return self.pack({"reply_to": identifier, "type": "error", "message": "ID reutilizado com outro comando"})
        if type(identifier) is int and identifier <= self.highest_identifier:
            return self.pack({"reply_to": identifier, "type": "error", "message": "ID fora da janela de repetição"})
        command_started = time.monotonic()
        try:
            if type(message.get("version")) is not int or message["version"] != 1 or type(identifier) is not int or not 1 <= identifier <= 4294967295:
                raise ValueError("Envelope inválido")
            kind, payload = message["type"], message.get("payload", {})
            if not isinstance(payload, dict):
                raise ValueError("Payload deve ser um objeto")
            if kind == "hello":
                self.multiplex = payload.get("multiplex") is True
                self.frame_bytes = getattr(self, "negotiated_frame_bytes", 20) if self.multiplex else 20
                pairing.request(self)
                self.ready = pairing.active is self
                result = {"type": "hello_ack", "requires_authorization": not self.ready,
                          "protocol_version": 1, "device": settings.name(), "device_id": settings.identity(),
                          "program_versions": [PROGRAM_VERSION],
                          "program_features": ["block_id", "text_layers", "module_mapping", "motion_leases", "stepper_telemetry", "temporary_audio"],
                          "program_limits": {"nodes": MAX_PROGRAM_NODES, "depth": MAX_PROGRAM_DEPTH},
                          "transport": {"multiplex": self.multiplex, "transfer_window": True, "keepalive": True, "background_keepalive": True},
                          "limits": {"frame_bytes": self.frame_bytes, "message_bytes": MAX_MESSAGE_BYTES,
                                     "fragments": MAX_FRAGMENTS, "fragment_timeout_seconds": FRAGMENT_TIMEOUT},
                          "data": {"input_channels": 32, "output_queue": 64, "string_bytes": 256},
                          "commands": ["transport.ping", "transport.window", "execution.input", "file.list", "project.list", "project.begin", "project.chunk", "project.commit", "project.read", "project.delete", "asset.list", "asset.delete", "asset.clear", "asset.begin", "asset.chunk", "asset.commit", "program.upload", "program.start", "program.stop", "execution.status", "modules.list", "device.info", "device.audio.capture", "device.camera.detect", "device.volume", "device.name", "wifi.scan", "wifi.connect", "wifi.disconnect"]}
                if self.ready:
                    result.update(await self.initial_state())
            elif kind == "authorize":
                pairing.authorize(self, payload.get("pin"))
                self.ready = True
                result = {"type": "authorized", **await self.initial_state()}
            elif not self.ready:
                raise ValueError("Sessão não iniciada")
            elif kind == "transport.ping":
                background = payload.get('background', False)
                if type(background) is not bool:
                    raise ValueError('Estado da aba deve ser booleano')
                self.background_until = time.monotonic() + 1800 if background else 0.0
                result = {"type": "transport.pong"}
            elif kind == "transport.window":
                active = payload.get('active')
                if type(active) is not bool:
                    raise ValueError('Estado da janela de transferência inválido')
                self.transfer_until = time.monotonic() + 30 if active else 0.0
                result = {'type': 'transport.window', 'active': active, 'expires_seconds': 30 if active else 0}
            elif kind == "file.list":
                directory = payload.get('directory', '')
                if directory == '':
                    entries = [{'name': name, 'kind': 'directory'} for name in ('programs', 'images', 'videos', 'audio')]
                elif directory == 'programs':
                    entries = [{'name': item['name'], 'id': item['id'], 'size': item['size'], 'kind': 'program'}
                               for item in self.projects.list()]
                elif directory in ('images', 'videos', 'audio'):
                    entries = [{'name': item['name'], 'sha256': item['sha256'], 'size': item['size'], 'kind': 'asset'}
                               for item in self.executor.assets.list() if item['kind'] == directory]
                else:
                    raise ValueError('Diretório indisponível')
                result = {'type': 'file.list', 'directory': directory, 'entries': entries}
            elif kind == 'project.list':
                result = {'type': 'project.list', 'projects': self.projects.list()}
            elif kind == 'project.begin':
                if self.project_upload is not None:
                    self.project_upload.abort()
                    self.project_upload = None
                self.project_upload = self.projects.begin(payload['id'], payload['sha256'], payload['size'])
                result = {'type': 'project.ready', 'chunk_bytes': 4096}
            elif kind == 'project.chunk':
                if self.project_upload is None:
                    raise ValueError('Transferência de programa não iniciada')
                try:
                    data = base64.b64decode(payload['data'], validate=True)
                except (binascii.Error, ValueError) as error:
                    raise ValueError('Fragmento deve usar base64 válido') from error
                result = {'type': 'project.progress', 'offset': self.project_upload.write(payload['offset'], data)}
            elif kind == 'project.commit':
                if self.project_upload is None:
                    raise ValueError('Transferência de programa não iniciada')
                upload, self.project_upload = self.project_upload, None
                upload.commit()
                result = {'type': 'project.saved', 'projects': self.projects.list()}
            elif kind == 'project.read':
                result = {'type': 'project.data', **self.projects.chunk(payload['id'], payload['offset'])}
            elif kind == 'project.delete':
                self.projects.delete(payload['id'])
                result = {'type': 'project.deleted', 'projects': self.projects.list()}
            elif kind == "asset.list":
                result = {"type": "asset.list", "assets": self.executor.assets.list()}
            elif kind == "asset.delete":
                if self.executor.status()["status"] == "running":
                    raise ValueError("Pare o programa antes de remover arquivos")
                self.executor.assets.delete(payload["name"])
                result = {"type": "asset.deleted", "assets": self.executor.assets.list()}
            elif kind == "asset.clear":
                if self.executor.status()["status"] == "running":
                    raise ValueError("Pare o programa antes de limpar os arquivos")
                if self.asset_upload is not None:
                    self.asset_upload.abort()
                    self.asset_upload = None
                self.executor.assets.clear()
                result = {"type": "asset.cleared"}
            elif kind == "asset.begin":
                if self.executor.status()["status"] == "running":
                    raise ValueError("Pare o programa antes de transferir arquivos")
                if self.asset_upload is not None:
                    self.asset_upload.abort()
                    self.asset_upload = None
                self.asset_upload = self.executor.assets.begin(payload["sha256"], payload["name"], payload["size"])
                result = {"type": "asset.ready", "complete": self.asset_upload is None, "chunk_bytes": 4096}
            elif kind == "asset.chunk":
                if self.asset_upload is None:
                    raise ValueError("Transferência de arquivo não iniciada")
                try:
                    data = base64.b64decode(payload["data"], validate=True)
                except (binascii.Error, ValueError) as error:
                    raise ValueError("Fragmento deve usar base64 válido") from error
                result = {"type": "asset.progress", "offset": self.asset_upload.write(payload["offset"], data)}
            elif kind == "asset.commit":
                if self.asset_upload is None:
                    raise ValueError("Transferência de arquivo não iniciada")
                upload, self.asset_upload = self.asset_upload, None
                upload.commit()
                result = {"type": "asset.accepted", "sha256": upload.digest}
            elif kind == "program.upload":
                result = {"type": "program.accepted", "program_id": self.executor.upload(Program.model_validate(payload))}
            elif kind == "program.start":
                if self.execution and not self.execution.done():
                    raise ValueError("Já existe execução ativa")
                program_id = payload["program_id"]
                generation = self.generation
                execution_id = await asyncio.to_thread(self.executor.prepare_start, program_id)
                if not self.ready or generation != self.generation:
                    self.executor.stop()
                    self.execution = asyncio.create_task(self.run_program(program_id, execution_id))
                    raise ValueError("Sessão desconectada durante o início")
                self.execution = asyncio.create_task(self.run_program(program_id, execution_id))
                result = {"type": "program.started", "program_id": program_id, "execution_id": execution_id}
            elif kind == "execution.input":
                if set(payload) != {"execution_id", "channel", "value_type", "value"}:
                    raise ValueError("Campos de entrada SER inválidos")
                item = self.executor.data.receive(**payload)
                result = {"type": "execution.input.accepted", "execution_id": payload["execution_id"], **item}
            elif kind == "execution.status":
                result = {"type": "execution.status", "execution": self.executor.status()}
            elif kind == "modules.list":
                result = {"type": "modules", "modules": self.modules.inventory() if self.modules else []}
            elif kind == "device.info":
                result = {'type': 'device.info', **await self.device_info(include_readings=True)}
            elif kind == "device.audio.capture":
                if self.executor.status()["status"] == "running":
                    raise ValueError("Pare o programa antes de testar o microfone")
                if not self.native:
                    raise ValueError("Áudio SER não configurado")
                capture = await asyncio.to_thread(self.native.capture)
                result = {'type': 'device.audio.capture', 'capture': capture}
            elif kind == "device.camera.detect":
                if self.executor.status()["status"] == "running":
                    raise ValueError("Pare o programa antes de testar a câmera")
                if not self.native:
                    raise ValueError("Câmera SER não configurada")
                from runtime.vision.catalog import coco_label_pt
                raw = await asyncio.to_thread(self.native.camera.detect)
                summarized = []
                for item in raw[:16]:
                    box = item.get("box") or {}
                    cx = (float(box.get("x", 0.0)) + float(box.get("width", 0.0)) / 2.0) * 100.0
                    cy = (float(box.get("y", 0.0)) + float(box.get("height", 0.0)) / 2.0) * 100.0
                    bx = round(min(max(float(box.get("x", 0.0)) * 100.0, 0.0), 100.0), 1)
                    by = round(min(max(float(box.get("y", 0.0)) * 100.0, 0.0), 100.0), 1)
                    bw = round(min(max(float(box.get("width", 0.0)) * 100.0, 0.0), 100.0 - bx), 1)
                    bh = round(min(max(float(box.get("height", 0.0)) * 100.0, 0.0), 100.0 - by), 1)
                    class_id = int(item.get("class_id", -1))
                    label = coco_label_pt(class_id, item.get("label_pt") or item.get("label"))
                    summarized.append({
                        "label": label,
                        "confidence": round(float(item.get("confidence", 0.0)) * 100.0, 1),
                        "x": round(min(max(cx, 0.0), 100.0), 1),
                        "y": round(min(max(cy, 0.0), 100.0), 1),
                        "box": {"x": bx, "y": by, "width": bw, "height": bh},
                    })
                result = {
                    "type": "device.camera.detect",
                    "detections": summarized,
                    "vision": self._vision_capabilities(),
                }
                if bool(payload.get("include_image")) and hasattr(self.native.camera, "capture_preview"):
                    try:
                        preview = await asyncio.to_thread(self.native.camera.capture_preview)
                    except Exception:
                        preview = None
                    if preview is not None:
                        raw_bytes, mime = preview
                        if raw_bytes:
                            encoded = base64.b64encode(raw_bytes).decode("ascii")
                            if len(encoded) <= 9000:
                                result["image"] = {"mime": mime, "data": encoded}
            elif kind == "device.volume":
                result = {'type': 'device.settings', 'settings': await asyncio.to_thread(settings.set_volume, payload.get('value'))}
            elif kind == "device.name":
                result = {'type': 'device.settings', 'settings': await asyncio.to_thread(settings.set_name, payload.get('value'))}
            elif kind == "wifi.scan" and self.connectivity:
                result = {'type': 'wifi.networks', 'networks': (await asyncio.to_thread(self.connectivity.scan_wifi))[:32]}
            elif kind == "wifi.connect" and self.connectivity:
                if not isinstance(payload.get('ssid'), str) or not 1 <= len(payload['ssid']) <= 32 or not isinstance(payload.get('password'), str) or len(payload['password']) > 64:
                    raise ValueError('Rede ou senha inválida')
                await asyncio.to_thread(self.connectivity.connect_wifi, payload['password'], payload['ssid'])
                result = {'type': 'wifi.connected'}
            elif kind == "wifi.disconnect" and self.connectivity:
                await asyncio.to_thread(self.connectivity.disconnect_wifi)
                result = {'type': 'wifi.disconnected'}
            elif kind == "program.stop":
                self.executor.stop()
                result = {"type": "program.stopped", "execution": self.executor.status()}
            else:
                raise ValueError("Comando indisponível")
        except (ValueError, KeyError, TypeError, LookupError, OSError, ArithmeticError, RuntimeError, subprocess.SubprocessError) as error:
            logging.getLogger("uvicorn.error").warning(
                "SER comando %s recusado: %s", message.get("type", "?"), error)
            result = {"type": "error", "message": str(error)[:1024]}
        if message.get("type") in ("hello", "authorize", "modules.list", "device.info", "asset.list", "program.upload", "program.start", "program.stop"):
            logging.getLogger("uvicorn.error").info(
                "SER BLE comando %s -> %s processamento=%.3fs", message.get("type"), result.get("type", "?"), time.monotonic() - command_started)
        reply = self.pack({"reply_to": identifier, **result})
        if type(identifier) is int and generation == self.generation:
            self.highest_identifier = max(self.highest_identifier, identifier)
            self.replies[identifier] = (fingerprint, reply)
            if len(self.replies) > 128:
                self.replies.popitem(last=False)
        return reply

    @staticmethod
    def _ip():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
                connection.connect(('192.0.2.1', 80))
                return connection.getsockname()[0]
        except OSError:
            return None
