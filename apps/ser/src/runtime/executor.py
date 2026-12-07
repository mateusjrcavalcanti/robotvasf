from tempfile import TemporaryDirectory
from pathlib import Path

from runtime.event_state import Samples
from runtime.timing import Timings, RevisionSignal
from runtime.event_scheduler import EventScheduler
from threading import Event, Lock, Thread, local
import logging
import json
from copy import deepcopy
import time
import math
import operator
import random

from runtime.native.display import Display
from runtime.assets import assets
from runtime import context, learning
from runtime.diagnostics import executions
from runtime.vision import objects as vision_objects
from runtime.vision import classification as vision_classification
from runtime.vision import segmentation as vision_segmentation
from runtime.vision import poses as vision_poses
from runtime.vision import conventional as vision_conventional
from runtime.vision import codes as vision_codes
from runtime.vision import tracking as vision_tracking
from runtime.data import RuntimeData
from runtime.modules import ambiental, infravermelho, motor_de_passo, servomotor
from runtime.modules.catalog import module_at
from runtime.program import (
    EventSource, DataRead, DataPublish, Program, SensorReading, StepperReading, NativeReading, OrientationQuestion, CameraQuestion,
    VisionObjectMetric, VisionObjectList, VisionClassifyRegion, VisionSegmentMetric, VisionSegmentDominant, VisionPoseMetric, VisionConventionalMetric, VisionCodeRead, VisionTrackMetric, VisionClassificationMetric, ListCreate, ListLength, ListGet, ListContains,
    MarkHeading, Calculation, VariableRead, ProcedureValue, ShowText,
    ClearDisplay, DisplayMedia, DisplayCamera, DisplayPosition, DisplaySize, AudioAction, Wait, ModuleAction, StepperRun, StepperTurn, Repeat, Forever, ForEach, Condition, WaitUntil, Stop,
    VariableWrite, ProcedureCall, ProcedureReturn,
)


LOGGER = logging.getLogger("uvicorn.error")


class ProgramNotFound(LookupError):
    pass


class ProcedureReturned(Exception):
    def __init__(self, value):
        self.value = value


class ProgramBlockError(ValueError):
    """Execution failure with the Blockly source identifier attached."""


class Executor:
    def __init__(self, display: Display, modules=None, asset_store=None) -> None:
        self.data = RuntimeData()
        self.assets = asset_store or assets
        self._playback_lock = Lock()
        self._program_audio_cancel = Event()
        self._preview_cancel = None
        self._capture_lock = Lock()
        self._capture = None
        self.recording = None
        self._recording_directory = None
        self._external_failure = False
        self._display = display
        self._modules = modules
        self._lock = Lock()
        self._program: Program | None = None
        self._program_id = 0
        self._execution_id = 0
        self._running = False
        self._stop = Event()
        self._state = "idle"
        self._error = None
        self._active_program = None
        self._active_program_id = None
        self._required = {}
        self._required_vision_mode: str | None = None
        self._variables = {}
        self._procedures = {}
        self._locals = local()
        self._value_lock = __import__("threading").RLock()
        self._actuator_locks = {}
        self._samples = Samples()
        self.timings = Timings()
        from runtime.renewal_probe import RenewalProbe
        self.renewal_probe = RenewalProbe()
        self.view_changes = getattr(self._display, "changes", RevisionSignal())
        self._resource_events = {}
        self._media_notifications = set()
        self._heading = learning.Heading()
        self._started_at = 0.0
        self._completed_display = None
        self._completed_display_until = 0.0

    @staticmethod
    def _record_execution(status, **fields):
        entry = executions.record(status, **fields)
        detail = ", ".join(f"{key}={value}" for key, value in entry.items()
                           if key not in {"time", "status"})
        LOGGER.info("SER programa %s%s", status, f": {detail}" if detail else "")
        return entry

    def variable(self, name):
        stack = getattr(self._locals, "frames", [])
        if stack and name in stack[-1]:
            return stack[-1][name]
        with self._value_lock:
            return self._variables.get(name)

    def assign(self, name, value):
        stack = getattr(self._locals, "frames", [])
        if stack and name in stack[-1]:
            stack[-1][name] = value
        else:
            with self._value_lock:
                if name not in self._variables and len(self._variables) >= 128:
                    raise ValueError("Limite de variáveis excedido")
                self._variables[name] = value

    def call(self, name, arguments):
        procedure = self._procedures.get(name)
        if procedure is None or len(arguments) != len(procedure.parameters):
            raise ValueError("Procedimento ou argumentos inválidos")
        stack = getattr(self._locals, "frames", [])
        if len(stack) >= 20:
            raise ValueError("Limite de chamadas de procedimento excedido")
        values = [self.value(argument) for argument in arguments]
        self._locals.frames = stack
        stack.append(dict(zip(procedure.parameters, values)))
        try:
            try:
                self.run(procedure.body)
                return self.value(procedure.return_value) if procedure.returns else None
            except ProcedureReturned as result:
                return result.value
        finally:
            stack.pop()

    @staticmethod
    def number(value):
        if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1e12:
            raise ValueError("Operando numérico inválido")
        return value

    @classmethod
    def integer(cls, value):
        value = cls.number(value)
        if value != int(value):
            raise ValueError("Valor deve ser inteiro")
        return int(value)

    @staticmethod
    def _format_text(value) -> str:
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        return str(value)

    @staticmethod
    def _list_equal(left, right) -> bool:
        if left == right:
            return type(left) is type(right) or {type(left), type(right)} <= {int, float}
        return False

    @staticmethod
    def _sample_key(value):
        def clean(item):
            if isinstance(item, dict):
                return {key: clean(child) for key, child in item.items() if key not in ("block_id", "sample_source")}
            if isinstance(item, list):
                return [clean(child) for child in item]
            return item
        return json.dumps(clean(value.model_dump(warnings=False)), sort_keys=True)

    def value(self, value):
        if not hasattr(value, "model_dump"):
            return self._value(value)
        key = self._sample_key(value)
        if getattr(value, "sample_source", "current") == "event":
            occurrence = getattr(self._locals, "occurrence", {})
            if key not in occurrence:
                raise ValueError("Esta leitura não pertence ao evento atual")
            return deepcopy(occurrence[key])
        result = self._value(value)
        capture = getattr(self._locals, "capture", None)
        if capture is not None:
            capture[key] = deepcopy(result)
        return result

    def run_occurrence(self, body, snapshot, frames=None):
        received=snapshot.get('_event_received_ns')
        if received: self.timings.observe('event.receive_to_action',(time.monotonic_ns()-received)/1e6)
        self._locals.frames = frames if frames is not None else []
        self._locals.occurrence = snapshot
        try:
            return self.run(body)
        finally:
            self._locals.occurrence = {}
            self._locals.frames = []

    def _value(self, value):
        if self._stop.is_set():
            raise ValueError(self._error or "Execução interrompida")
        if isinstance(value, EventSource):
            if value.resource == "ir_pair":
                left = bool(self.value(SensorReading(operation="module.read", address=value.address, sensor="infrared", channel=value.left_channel)))
                right = bool(self.value(SensorReading(operation="module.read", address=value.right_address, sensor="infrared", channel=value.right_channel)))
                return "ambos" if left and right else "esquerda" if left else "direita" if right else "nenhum"
            if value.resource == "data":
                with self.data.lock:
                    item = self.data.inputs.get(value.channel)
                    return item.get("sequence", 0) if item else 0
            if value.state in ("available", "unavailable", "ready"):
                if value.address:
                    present = any(item.get("address") == value.address and item.get("available", True)
                                  for item in self._modules.inventory())
                elif value.resource in ("camera", "imu"):
                    device = getattr(context.native(), value.resource)
                    try:
                        caps = device.capabilities() if hasattr(device, "capabilities") else device.read()
                        present = caps.get("available", True)
                        if value.state == "ready" and value.resource == "camera":
                            present = present and not caps.get("loading", False)
                    except (ValueError, LookupError, OSError):
                        present = False
                else:
                    present = context.native().audio is not None
                return bool(present) if value.state != "unavailable" else not present
            with self._lock:
                return self._resource_events.get((value.resource, value.address, value.state), 0)
        if isinstance(value, DataRead):
            return self.data.read(self.value(value.channel), self.value(value.default))
        if isinstance(value, VariableRead):
            return self.variable(value.name)
        if isinstance(value, ProcedureValue):
            return self.call(value.name, value.arguments)
        if isinstance(value, OrientationQuestion):
            read = context.native().imu.read
            if value.operation == "orientation.turned":
                return self._heading.turned(read, value.side, value.angle)
            if value.operation == "orientation.tilted":
                return learning.is_tilted(read(), value.side)
            return learning.is_turning(read(), value.side)
        if isinstance(value, CameraQuestion):
            label = self.value(value.label)
            if not isinstance(label, str) or len(label) > 96:
                raise ValueError("Identifique o objeto por nome ou classe")
            count = learning.count_objects(label)
            return count if value.operation == "camera.count" else count > 0
        if isinstance(value, VisionObjectMetric):
            label = self.value(value.label)
            if not isinstance(label, str) or len(label) > 96:
                raise ValueError("Identifique o objeto por nome ou classe")
            detections = vision_objects.current_detections()
            return vision_objects.metric(detections, label, value.selection, value.metric, min_confidence=50.0)
        if isinstance(value, VisionObjectList):
            min_conf = self.number(self.value(value.min_confidence))
            if not 0 <= min_conf <= 100:
                raise ValueError("Confiança mínima fora de 0 a 100%")
            detections = vision_objects.current_detections()
            return vision_objects.list_labels(detections, min_confidence=min_conf, limit=64)
        if isinstance(value, VisionClassifyRegion):
            return vision_classification.top_region(
                self.number(self.value(value.x)), self.number(self.value(value.y)),
                self.number(self.value(value.width)), self.number(self.value(value.height)))
        if isinstance(value, VisionSegmentMetric):
            return vision_segmentation.metric(value.class_id, value.metric,
                (self.number(self.value(value.x)), self.number(self.value(value.y)),
                 self.number(self.value(value.width)), self.number(self.value(value.height))))
        if isinstance(value, VisionSegmentDominant):
            return vision_segmentation.dominant()
        if isinstance(value, VisionPoseMetric):
            return vision_poses.metric(value.metric, value.point, value.point_b, value.point_c, value.gesture)
        if isinstance(value, VisionConventionalMetric):
            threshold = self.integer(self.value(value.threshold)) if value.algorithm == "line" else 90
            if not 0 <= threshold <= 255:
                raise ValueError("Limiar de linha fora de 0 a 255")
            target = f"{value.polarity}:{threshold}" if value.algorithm == "line" else value.target
            return vision_conventional.measure(value.algorithm, value.metric, target,
                (self.number(self.value(value.x)), self.number(self.value(value.y)),
                 self.number(self.value(value.width)), self.number(self.value(value.height))))
        if isinstance(value, VisionCodeRead):
            return vision_codes.read(value.kind, value.metric)
        if isinstance(value, VisionTrackMetric):
            return vision_tracking.metric(str(self.value(value.label)), value.metric,
                (self.number(self.value(value.x)), self.number(self.value(value.y)),
                 self.number(self.value(value.width)), self.number(self.value(value.height))))
        if isinstance(value, VisionClassificationMetric):
            return vision_classification.metric_region(value.metric, str(self.value(value.target)),
                self.integer(self.value(value.count)), self.number(self.value(value.x)),
                self.number(self.value(value.y)), self.number(self.value(value.width)),
                self.number(self.value(value.height)))
        if isinstance(value, ListCreate):
            items = []
            for entry in value.items:
                evaluated = self.value(entry)
                if isinstance(evaluated, list):
                    raise ValueError("Listas aninhadas não são suportadas")
                items.append(evaluated)
            return items
        if isinstance(value, ListLength):
            target = self.value(value.list)
            if not isinstance(target, list):
                raise ValueError("Valor informado não é uma lista")
            return len(target)
        if isinstance(value, ListGet):
            target = self.value(value.list)
            if not isinstance(target, list):
                raise ValueError("Valor informado não é uma lista")
            index = self.integer(self.value(value.index))
            if not 1 <= index <= len(target):
                raise ValueError("Índice fora dos limites da lista")
            return target[index - 1]
        if isinstance(value, ListContains):
            target = self.value(value.list)
            if not isinstance(target, list):
                raise ValueError("Valor informado não é uma lista")
            needle = self.value(value.item)
            return any(self._list_equal(item, needle) for item in target)
        if isinstance(value, NativeReading):
            if value.sensor == "microphone_peak":
                if self._capture is None:
                    raise ValueError("Capture o microfone antes de consultar o pico")
                return self._capture["peak"]
            reading = self._samples.read("imu", context.native().imu.read)[value.sensor]
            return reading[value.axis] if isinstance(reading, list) else reading
        if isinstance(value, StepperReading):
            if self._modules is None: raise ValueError('SPI indisponível')
            reading=self._samples.read(('module',value.address),lambda:self._modules.readings(value.address))
            return motor_de_passo.motor_metric(reading,value.metric)
        if isinstance(value, SensorReading):
            if self._modules is None:
                raise ValueError("SPI indisponível")
            reading = getattr(self._locals,"source_snapshots",{}).get(value.address)
            if reading is None:
                reading = self._samples.read(("module", value.address), lambda: self._modules.readings(value.address))
            if value.sensor == "infrared":
                if not 0 <= value.channel < module_at(value.address).infrared_channels:
                    raise ValueError("Canal infravermelho inválido")
                return bool(reading["infrared"][value.channel])
            measured = reading[value.sensor]
            if measured is None:
                raise ValueError(f"Leitura {value.sensor} indisponível no módulo 0x{value.address:02X}")
            return float(measured)
        if not isinstance(value, Calculation):
            return value
        function = value.function
        arity = {"NOT": 1, "BETWEEN": 3, "TERNARY": 3, "CONSTRAIN": 3,
                 "ROUND": 1, "ROUNDUP": 1, "ROUNDDOWN": 1, "ROOT": 1, "ABS": 1,
                 "NEG": 1, "LN": 1, "LOG10": 1, "EXP": 1, "POW10": 1}.get(function, 2)
        if function != "JOIN" and len(value.values) != arity:
            raise ValueError("Quantidade de operandos inválida")
        if function == "AND":
            return bool(self.value(value.values[0])) and bool(self.value(value.values[1]))
        if function == "OR":
            return bool(self.value(value.values[0])) or bool(self.value(value.values[1]))
        if function == "TERNARY":
            return self.value(value.values[1] if self.value(value.values[0]) else value.values[2])
        values = [self.value(item) for item in value.values]
        if function == "NOT":
            return not values[0]
        if function == "BETWEEN":
            return values[1] <= values[0] <= values[2]
        if function == "JOIN":
            result = "".join(self._format_text(item) for item in values)
            if len(result) > 4096:
                raise ValueError("Texto excede 4096 caracteres")
            return result
        functions = {
            "ADD": operator.add, "MINUS": operator.sub, "MULTIPLY": operator.mul,
            "DIVIDE": operator.truediv, "POWER": operator.pow, "MODULO": operator.mod,
            "EQ": operator.eq, "NEQ": operator.ne, "LT": operator.lt, "LTE": operator.le,
            "GT": operator.gt, "GTE": operator.ge,
            "RANDOM_INT": lambda a, b: random.randint(min(int(a), int(b)), max(int(a), int(b))),
            "ROUND": round, "ROUNDUP": math.ceil, "ROUNDDOWN": math.floor,
            "CONSTRAIN": lambda x, low, high: min(max(x, low), high),
            "ROOT": math.sqrt, "ABS": abs, "NEG": operator.neg, "LN": math.log,
            "LOG10": math.log10, "EXP": math.exp, "POW10": lambda x: 10 ** x,
        }
        if function not in {"EQ", "NEQ", "LT", "LTE", "GT", "GTE"}:
            values = [self.number(item) for item in values]
        if function in {"POWER", "POW10"} and abs(float(values[-1])) > 16:
            raise ValueError("Expoente fora do limite")
        result = functions[function](*values)
        if isinstance(result, complex) or isinstance(result, float) and not math.isfinite(result):
            raise ValueError("Resultado numérico inválido")
        return result

    def run(self, operations, depth=0):
        try:
            self.progress()
            return self._run(operations, depth)
        except (ProcedureReturned, ProgramBlockError):
            raise
        except Exception as error:
            block_id = getattr(self._locals, "active_block_id", None)
            if block_id:
                raise ProgramBlockError(f"{error} (bloco {block_id})") from error
            raise

    def progress(self):
        if self._modules is None: return
        if hasattr(self._modules,'renew_execution') and time.monotonic()-getattr(self,'_last_renew',0)>=.25:
            self.renewal_probe.requested()
            success=False
            try:
                with self.timings.measure('execution.renew_roundtrip'):
                    self._modules.renew_execution()
                self._last_renew=time.monotonic()
                success=True
            finally:
                self.renewal_probe.finished(success)
        if hasattr(self._modules,'resource_events'):
            for event in self._modules.resource_events():
                kind=event.get('kind','')
                if kind.startswith('motion.'):
                    state=kind.split('.',1)[1]
                    if state=='expired': raise ValueError(event.get('error') or 'Autorização do motor expirou')
                    self._publish_resource('stepper',event['address'],state)

    def wait(self,seconds):
        until=time.monotonic()+seconds
        while True:
            self.progress()
            remaining=until-time.monotonic()
            if remaining<=0: return False
            if self._stop.wait(min(.1,remaining)): return True

    def _run(self, operations, depth=0):
        if depth > 20:
            raise ValueError("Programa excede a profundidade suportada")
        for operation in operations:
            self.progress()
            self._locals.active_block_id = operation.block_id
            if self._stop.is_set():
                raise ValueError(self._error or "Execução interrompida")
            if isinstance(operation, DataPublish):
                self.data.publish(self.value(operation.channel), self.value(operation.value))
            elif isinstance(operation, VariableWrite):
                with self._value_lock:
                    value = self.value(operation.value)
                    if operation.operation == "variable.change":
                        value = self.number(self.variable(operation.name)) + self.number(value)
                    self.assign(operation.name, value)
            elif isinstance(operation, ProcedureCall):
                self.call(operation.name, operation.arguments)
            elif isinstance(operation, ProcedureReturn):
                if not getattr(self._locals, "frames", []):
                    raise ValueError("Retorno fora de procedimento")
                if self.value(operation.condition):
                    raise ProcedureReturned(self.value(operation.value))
            elif isinstance(operation, StepperTurn):
                steps = learning.steps_for_turn(self.value(operation.value), operation.sense, operation.steps_per_turn)
                self._actuate(operation.address, motor_de_passo.move_steps, steps)
            elif isinstance(operation, MarkHeading):
                self._heading.mark(context.native().imu.read)
            elif isinstance(operation, ShowText):
                self._display.show_text(self._format_text(self.value(operation.text))[:512], operation.block_id, operation.position)
            elif isinstance(operation, ClearDisplay):
                if operation.scope == "text":
                    if not operation.key:
                        raise ValueError("Selecione o texto a remover")
                    self._display.show_text("", operation.key)
                if operation.scope in ("all", "texts"):
                    self._display.clear_texts()
                if operation.scope in ("all", "media"):
                    if getattr(self._display, "media", None) and self._display.media.get("kind") == "video":
                        self._publish_resource("video", 0, "stopped")
                    if hasattr(self._display, "clear_media"):
                        self._display.clear_media()
            elif isinstance(operation, AudioAction):
                if operation.operation == "audio.stop":
                    self._program_audio_cancel.set()
                    self._publish_resource("speaker", 0, "stopped")
                    continue
                audio_lock = self._capture_lock if operation.operation in ("audio.capture", "audio.capture_while") else self._playback_lock
                if not audio_lock.acquire(blocking=False):
                    raise ValueError("Entrada/saída de áudio ocupada por outro evento")
                try:
                    audio = context.native().audio
                    if operation.operation in ("audio.capture", "audio.capture_while"):
                        seconds = None if operation.operation == "audio.capture_while" else self.number(self.value(operation.seconds))
                        if seconds is not None and not 0 < seconds <= 30:
                            raise ValueError("Captura fora de 0 a 30 segundos")
                        if self._recording_directory is None:
                            self._recording_directory = TemporaryDirectory(prefix="robotvasf-audio-")
                        target = Path(self._recording_directory.name) / "capture.wav"
                        self.recording = None
                        self._capture = None
                        target.unlink(missing_ok=True)
                        try:
                            if seconds is None:
                                from runtime.recording import RecordingEnd
                                captured = audio.capture(None, self._stop, target,
                                                         finish=RecordingEnd(lambda: not self.value(operation.condition)))
                            else:
                                captured = audio.capture(seconds, self._stop, target)
                            if self._stop.is_set():
                                raise ValueError("Execução interrompida")
                            self._capture = captured
                            self.recording = target
                            LOGGER.info("SER áudio gravado: samples=%s duration_seconds=%s peak_pcm16=%s",
                                        captured.get("samples"), captured.get("seconds"), captured.get("peak"))
                        except Exception:
                            target.unlink(missing_ok=True)
                            raise
                    else:
                        self._program_audio_cancel.clear()
                        if self._stop.is_set():
                            self._program_audio_cancel.set()
                        try:
                            if operation.operation == "audio.note":
                                learning.play_note(operation.note, self.value(operation.seconds), self._program_audio_cancel)
                            elif operation.operation == "audio.play_recording":
                                with self._capture_lock:
                                    if self.recording is None or not self.recording.is_file():
                                        raise ValueError("Grave um áudio nesta execução antes de reproduzir")
                                    audio.play_file(self.recording, self._program_audio_cancel)
                                    LOGGER.info("SER áudio gravado: reprodução %s",
                                                "interrompida" if self._program_audio_cancel.is_set() else "concluída")
                            elif operation.operation == "audio.tone":
                                audio.play_tone(cancel=self._program_audio_cancel)
                            else:
                                name = self.value(operation.file)
                                asset = next((item for item in self._active_program.assets if item.name == name), None)
                                if asset is None or not name.lower().endswith(".wav"):
                                    raise ValueError("Áudio WAV não associado ao programa")
                                path = self.assets.resolve(asset.sha256, name)
                                while not self._program_audio_cancel.is_set():
                                    audio.play_file(path, self._program_audio_cancel)
                                    if not operation.loop or self._program_audio_cancel.wait(.01):
                                        break
                        except ValueError:
                            if not self._program_audio_cancel.is_set():
                                raise
                finally:
                    audio_lock.release()
            elif isinstance(operation, DisplayMedia):
                name = self.value(operation.file)
                asset = next((item for item in self._active_program.assets if item.name == name), None)
                if asset is None:
                    raise ValueError(f"Arquivo não associado ao programa: {name}")
                path = self.assets.resolve(asset.sha256, asset.name)
                kind = "image" if operation.operation == "display.show_image" else "video"
                if path.suffix.lower() not in ((".png", ".jpg", ".jpeg") if kind == "image" else (".mp4",)):
                    raise ValueError("Formato de mídia incompatível com o bloco")
                self._display.show_media(kind, asset.name, asset.sha256, operation.loop)
            elif isinstance(operation, DisplayCamera):
                if operation.operation == "display.hide_camera":
                    self._display.hide_camera()
                else:
                    camera = context.native().camera
                    caps = context.native().camera_capabilities()
                    if not caps.get("available", False):
                        raise ValueError("Câmera indisponível neste dispositivo")
                    if not hasattr(camera, "capture_preview"):
                        raise ValueError("Esta câmera não suporta transmissão ao vivo")
                    active_mode = caps.get("active_mode")
                    if operation.overlay:
                        if "objects" not in caps.get("installed_modes", []):
                            raise ValueError("Modelo de detecção de objetos não instalado no dispositivo")
                        if active_mode != "objects":
                            camera.ensure_mode("objects", cancel=self._stop)
                    elif active_mode not in ("conventional", "objects", "classification"):
                        camera.ensure_mode("conventional", cancel=self._stop)
                    threshold = self.number(self.value(operation.min_confidence))
                    if not 0 <= threshold <= 100:
                        raise ValueError("Confiança mínima fora de 0 a 100%")
                    self._display.show_camera(overlay=operation.overlay, min_confidence=threshold)
            elif isinstance(operation, DisplayPosition):
                x, y = self.number(self.value(operation.x)), self.number(self.value(operation.y))
                if not 0 <= x <= 800 or not 0 <= y <= 480:
                    raise ValueError("Posição fora da tela de 800×480")
                self._display.set_position(operation.position, x, y)
            elif isinstance(operation, DisplaySize):
                width, height = self.number(self.value(operation.width)), self.number(self.value(operation.height))
                if not 1 <= width <= 800 or not 1 <= height <= 480:
                    raise ValueError("Tamanho fora da tela de 800×480")
                self._display.set_size(width, height)
            elif isinstance(operation, Wait):
                seconds = float(self.value(operation.seconds))
                if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
                    raise ValueError("Espera fora de 0 a 86400 segundos")
                if self.wait(seconds):
                    raise ValueError(self._error or "Execução interrompida")
            elif isinstance(operation, Stop):
                self.stop()
                return
            elif isinstance(operation, Repeat):
                times = int(self.value(operation.times))
                if not 0 <= times <= 10000:
                    raise ValueError("Repetições fora de 0 a 10000")
                for _ in range(times):
                    self.run(operation.body, depth + 1)
                    if self._stop.wait(.001):
                        raise ValueError("Execução interrompida")
            elif isinstance(operation, Forever):
                while not self._stop.wait(.01):
                    self.run(operation.body, depth + 1)
                raise ValueError(self._error or "Execução interrompida")
            elif isinstance(operation, ForEach):
                target = self.value(operation.list)
                if not isinstance(target, list):
                    raise ValueError("Valor informado não é uma lista")
                for item in target:
                    if isinstance(item, list):
                        raise ValueError("Listas aninhadas não são suportadas")
                    self.assign(operation.variable, item)
                    self.run(operation.body, depth + 1)
                    if self._stop.wait(.001):
                        raise ValueError("Execução interrompida")
            elif isinstance(operation, Condition):
                self.run(operation.body if self.value(operation.condition) else operation.otherwise, depth + 1)
            elif isinstance(operation, WaitUntil):
                while not self.value(operation.condition):
                    if self.wait(.05):
                        raise ValueError(self._error or "Execução interrompida")
            elif self._modules is None:
                raise ValueError("SPI indisponível")
            elif isinstance(operation,StepperRun):
                speed=self.integer(self.value(operation.speed)); acceleration=self.integer(self.value(operation.acceleration))
                duration=self.number(self.value(operation.duration))
                motor_de_passo.run_motion(operation.address,operation.mode,operation.direction,duration,speed,acceleration,adapter=self._modules)
            elif operation.operation == "stepper.move":
                self._actuate(operation.address, motor_de_passo.move_steps, self.integer(self.value(operation.value)),
                              self.integer(self.value(operation.speed)),self.integer(self.value(operation.acceleration)))
            elif operation.operation == "stepper.stop":
                motor_de_passo.stop_stepper(operation.address, adapter=self._modules)
            else:
                self._actuate(operation.address, servomotor.position_servo, self.integer(self.value(operation.value)))

            resource = ("stepper" if isinstance(operation, StepperTurn) or isinstance(operation, (ModuleAction,StepperRun)) and operation.operation.startswith("stepper.")
                        else "servo" if isinstance(operation, ModuleAction) else
                        "microphone" if isinstance(operation, AudioAction) and operation.operation in ("audio.capture", "audio.capture_while") else
                        "speaker" if isinstance(operation, AudioAction) else
                        None)
            if resource and not (isinstance(operation, AudioAction) and self._program_audio_cancel.is_set() and operation.operation not in ("audio.capture", "audio.capture_while")) and not isinstance(operation,StepperRun) and not (resource=="stepper" and getattr(self._modules,"motion_notifications",False)):
                self._publish_resource(resource, getattr(operation, "address", 0),
                                       "stopped" if operation.operation.endswith("stop") else "completed")

    def media_state(self, revision, resource, state):
        with self._lock:
            media = self._display.snapshot().get("media")
            if not media or media.get("revision") != revision or media.get("kind") != resource or not self._running:
                return
            key = (revision, resource, state)
            if key in self._media_notifications:
                return
            self._media_notifications = {item for item in self._media_notifications if item[0] == revision}
            self._media_notifications.add(key)
            counter = (resource, 0, state)
            self._resource_events[counter] = self._resource_events.get(counter, 0) + 1

    def _publish_resource(self, resource, address, state):
        with self._lock:
            key = (resource, address, state)
            self._resource_events[key] = self._resource_events.get(key, 0) + 1
            if resource=='stepper' and state in ('started','stopped','completed'):
                changed=(resource,address,'changed')
                self._resource_events[changed]=self._resource_events.get(changed,0)+1
        if resource=='stepper': self._samples.invalidate(('module',address))

    def _actuate(self, address, function, *values):
        with self._lock:
            lock = self._actuator_locks.setdefault(address, Lock())
        while not lock.acquire(timeout=.05):
            if self._stop.is_set():
                raise ValueError("Execução interrompida")
        try:
            if self._stop.is_set():
                raise ValueError("Execução interrompida")
            return function(address, *values, adapter=self._modules)
        finally:
            lock.release()

    def preview_audio(self, path):
        cancel = Event()
        with self._lock:
            if self._running or self._preview_cancel is not None:
                raise ValueError("Saída de áudio ocupada")
            self._preview_cancel = cancel
        try:
            with self._playback_lock:
                try:
                    context.native().audio.play_file(path, cancel)
                except ValueError:
                    if not cancel.is_set():
                        raise
        finally:
            with self._lock:
                self._preview_cancel = None

    def stop_audio_preview(self):
        with self._lock:
            if self._preview_cancel is not None:
                self._preview_cancel.set()

    def stop(self):
        self._stop.set()
        self.view_changes.notify()
        self._program_audio_cancel.set()
        self.data.finish()
        if self._modules is not None and hasattr(self._modules, "cancel"):
            self._modules.cancel.set()

    def media_failed(self, revision):
        with self._lock:
            media = getattr(self._display, "media", None)
            if not self._running or media is None or media["revision"] != revision:
                return False
            self._error = f"Não foi possível decodificar a mídia: {media['name']}"
            self._external_failure = True
            self.stop()
            return True

    def display_failed(self, reason):
        with self._lock:
            if not self._running:
                return False
            self._error = f"Tela nativa indisponível: {reason}"
            self._external_failure = True
            self.stop()
            return True

    def asset_path(self, digest, name):
        with self._lock:
            program = self._active_program
            if program is None or not any(item.sha256 == digest and item.name == name for item in program.assets):
                raise ValueError("Arquivo não associado à execução")
        return self.assets.resolve(digest, name)

    def status(self) -> dict[str, int | str | None]:
        with self._lock:
            return {
                "id": self._execution_id or None,
                "status": self._state,
                "error": self._error,
                "program_id": self._active_program_id,
            }

    def display_status(self):
        with self._lock:
            if self._state == "completed":
                return self._completed_display, time.monotonic() < self._completed_display_until
            return self._display.snapshot(), False

    @staticmethod
    def requirements(program):
        required = {}
        procedures = {procedure.name: procedure for procedure in program.procedures}
        nodes = [0]
        sensor_capabilities = {
            "temperature_c": "ambiental", "humidity_percent": "ambiental",
            "light_percent": "ambiental", "infrared": "infravermelho",
        }
        def inspect(value, depth=0, procedure_scope=False):
            if depth > 40:
                raise ValueError("Programa excede a profundidade suportada")
            if isinstance(value, dict):
                operation = value.get("operation")
                if operation:
                    nodes[0] += 1
                    if nodes[0] > 1000:
                        raise ValueError("Programa excede 1000 operações/valores")
                if operation in {"procedure.call", "procedure.value"}:
                    procedure = procedures.get(value["name"])
                    if procedure is None or len(value["arguments"]) != len(procedure.parameters):
                        raise ValueError("Procedimento ou argumentos inválidos")
                    if operation == "procedure.value" and not procedure.returns:
                        raise ValueError("Procedimento não retorna valor")
                if operation == "procedure.return" and not procedure_scope:
                    raise ValueError("Retorno fora de procedimento")
                capability = sensor_capabilities.get(value.get("sensor")) if operation == "module.read" else {
                    "stepper.read": "motor_de_passo", "stepper.move": "motor_de_passo", "stepper.run": "motor_de_passo",
                    "stepper.turn": "motor_de_passo", "stepper.stop": "motor_de_passo",
                    "servo.position": "servomotor",
                }.get(operation)
                if operation == "event.source" and value.get("resource") == "ir_pair":
                    for address in (value["address"], value["right_address"]):
                        if "infravermelho" not in module_at(address).capabilities:
                            raise ValueError("Selecione dois sensores infravermelhos válidos")
                        required.setdefault(address, set()).add("infravermelho")
                if capability:
                    address = value["address"]
                    definition = module_at(address)
                    if capability not in definition.capabilities:
                        raise ValueError(f"0x{address:02X} não oferece {capability}")
                    if operation == "module.read" and value["sensor"] == "infrared":
                        channels = definition.infrared_channels
                        if value.get("channel", 0) >= channels:
                            raise ValueError(f"Canal infravermelho inválido em 0x{address:02X}")
                    required.setdefault(address, set()).add(capability)
                for key, item in value.items():
                    inspect(item, depth + 1, procedure_scope or key == "procedures")
            elif isinstance(value, list):
                for item in value:
                    inspect(item, depth + 1, procedure_scope)
        inspect(program.model_dump())
        return required

    @staticmethod
    def vision_requirement(program) -> str | None:
        object_ops = {"camera.sees", "camera.count", "vision.object.metric", "vision.object.list", "vision.track.metric"}
        classification_ops = {"vision.classification.region", "vision.classification.metric"}
        segmentation_ops = {"vision.segment.metric", "vision.segment.dominant"}
        pose_ops = {"vision.pose.metric"}
        neural_modes = set()
        def inspect(value, depth=0):
            if depth > 40:
                raise ValueError("Programa excede a profundidade suportada")
            if isinstance(value, dict):
                op = value.get("operation")
                if op in object_ops:
                    neural_modes.add("objects")
                if op in classification_ops:
                    neural_modes.add("classification")
                if op in segmentation_ops:
                    neural_modes.add("segmentation")
                if op in pose_ops:
                    neural_modes.add("poses")
                for item in value.values():
                    inspect(item, depth + 1)
            elif isinstance(value, list):
                for item in value:
                    inspect(item, depth + 1)
        inspect(program.model_dump())
        if len(neural_modes) > 1:
            raise ValueError("O programa combina modos de visão incompatíveis")
        required = next(iter(neural_modes), None)
        if program.vision is not None and required is not None and program.vision.mode != required:
            raise ValueError(f"Blocos de visão exigem o modo '{required}', não '{program.vision.mode}'")
        return required

    @staticmethod
    def initial_camera_overlay(program) -> bool | None:
        if program.operations:
            first = program.operations[0]
        else:
            starts = [event for event in program.events if event.event == "start"]
            first = starts[0].body[0] if len(starts) == 1 and starts[0].body else None
        if isinstance(first, DisplayCamera) and first.operation == "display.show_camera":
            return first.overlay
        return None

    def upload(self, program: Program) -> int:
        from runtime.module_mapping import prepare_mapping
        program = prepare_mapping(program, self._modules.inventory() if self._modules else [], self.assets.root)
        self.requirements(program)
        self.vision_requirement(program)
        for asset in program.assets:
            self.assets.resolve(asset.sha256, asset.name)
        with self._lock:
            self._program_id += 1
            self._program = program
            program_id = self._program_id
        self._record_execution(
            "received",
            program_id=program_id,
            operations=len(program.operations),
            events=len(program.events),
            assets=len(program.assets),
            vision=program.vision.mode if program.vision is not None else None,
        )
        return program_id

    def prepare_start(self, program_id: int) -> int:
        with self._lock:
            if self._preview_cancel is not None:
                raise ValueError("Pare a reprodução em Arquivos antes de iniciar o programa")
            if self._running:
                raise ValueError("Já existe execução ativa")
            if type(program_id) is not int or self._program is None or program_id != self._program_id:
                raise ProgramNotFound("Programa indisponível")
            program = self._program
            from runtime.module_mapping import resolve_program
            program = resolve_program(program, self._modules.inventory() if self._modules else [])
            for asset in program.assets:
                self.assets.resolve(asset.sha256, asset.name)
            required = self.requirements(program)
            vision_mode = self.vision_requirement(program)
            if vision_mode is not None:
                caps = context.native().camera_capabilities()
                if not caps.get("available", False):
                    raise ValueError("Câmera indisponível neste dispositivo")
                if vision_mode not in caps.get("installed_modes", []):
                    raise ValueError(f"Modelo de visão '{vision_mode}' não instalado no dispositivo")
                if vision_mode not in caps.get("implemented_modes", caps.get("installed_modes", [])):
                    raise ValueError(f"Modo de visão '{vision_mode}' ainda não implementado no dispositivo")
            inventory = {module["address"]: set(module["capabilities"]) for module in self._modules.inventory()} if self._modules else {}
            missing = set(required) - inventory.keys()
            if missing:
                raise ValueError(f"Módulos ausentes: {sorted(missing)}")
            for address, capabilities in required.items():
                if not capabilities <= inventory[address]:
                    raise ValueError(f"Capacidades indisponíveis em 0x{address:02X}")
            self._execution_id += 1
            self._active_program = program
            self._active_program_id = program_id
            self._required = required
            self._required_vision_mode = vision_mode
            self._variables = dict.fromkeys(program.variables)
            self._capture = None
            self.recording = None
            self._procedures = {procedure.name: procedure for procedure in program.procedures}
            self._heading.reset()
            self._samples = Samples()
            self._resource_events.clear()
            self._media_notifications.clear()
            self._started_at = time.monotonic()
            if hasattr(self._display, "reset"):
                self._display.reset()
            self.data.start(self._execution_id)
            self._running = True
            self._state = "running"
            self.view_changes.notify()
            self._error = None
            self._external_failure = False
            self._stop.clear()
            if self._modules is not None and hasattr(self._modules, "cancel"):
                self._modules.cancel.clear()
            execution_id = self._execution_id
        self._record_execution("started", program_id=program_id, execution_id=execution_id)
        return execution_id

    def start(self, program_id: int) -> int:
        return self.execute_reserved(self.prepare_start(program_id))

    def execute_reserved(self, execution_id: int) -> int:
        with self._lock:
            if not self._running or execution_id != self._execution_id:
                raise ValueError("Execução não reservada")
            program = self._active_program
            required = self._required
            vision_mode = self._required_vision_mode
            program_id = self._active_program_id
        self._record_execution("running", program_id=program_id, execution_id=execution_id)
        finished = Event()
        lost = []
        def watch_modules():
            while not finished.wait(.5):
                if not required:
                    continue
                try:
                    available = {module["address"] for module in self._modules.inventory()}
                    missing = set(required) - available
                    if not missing:
                        continue
                except (OSError, LookupError, ValueError):
                    missing = set(required)
                lost.extend(sorted(missing))
                self._error = f"Módulos ausentes: {lost}"
                self.stop()
                return
        monitor = Thread(target=watch_modules, daemon=True)
        monitor.start()
        failure = None
        cleanup_failed = False
        event_failed = False
        camera = None
        try:
            native = hasattr(self._display, "native_eligible") and self._display.native_eligible(program)
            native = native and self._display.prepare_native()
            def camera_requested(value):
                if isinstance(value, dict):
                    return value.get("operation") == "display.show_camera" or any(
                        camera_requested(item) for item in value.values())
                return isinstance(value, list) and any(camera_requested(item) for item in value)
            def camera_overlay(value):
                if isinstance(value, dict):
                    return (value.get("operation") == "display.show_camera" and value.get("overlay", True)) or any(
                        camera_overlay(item) for item in value.values())
                return isinstance(value, list) and any(camera_overlay(item) for item in value)
            dumped_program = program.model_dump()
            uses_camera = camera_requested(dumped_program)
            camera = context.native().camera if native or vision_mode is not None or uses_camera else None
            if native:
                try:
                    if uses_camera:
                        mode = vision_mode or ("objects" if camera_overlay(dumped_program) else "conventional")
                        early_overlay = self.initial_camera_overlay(program)
                        if early_overlay is not None:
                            self._display.show_camera(overlay=early_overlay)
                        camera.ensure_mode(mode, cancel=self._stop, native_preview=True,
                                           display_provider=self._display.snapshot,
                                           media_resolver=self.assets.resolve,
                                           media_failed=self.media_failed)
                    else:
                        if vision_mode is not None:
                            camera.ensure_mode(vision_mode, cancel=self._stop)
                        camera.start_display_only(self._display.snapshot,
                                                  media_resolver=self.assets.resolve,
                                                  media_failed=self.media_failed,
                                                  display_failed=self.display_failed,
                                                  preserve_camera=vision_mode is not None)
                except Exception:
                    self._display.finish_native()
                    if self._stop.is_set():
                        raise
                    if vision_mode is not None:
                        camera.ensure_mode(vision_mode, cancel=self._stop)
            elif uses_camera:
                mode = vision_mode or ("objects" if camera_overlay(dumped_program)
                                       or camera.capabilities().get("active_mode") == "objects" else "conventional")
                early_overlay = self.initial_camera_overlay(program)
                if early_overlay is not None:
                    self._display.show_camera(overlay=early_overlay)
                camera.ensure_mode(mode, cancel=self._stop)
            elif vision_mode is not None:
                camera.ensure_mode(vision_mode, cancel=self._stop)
            if hasattr(self._modules,"begin_execution"):
                self._modules.begin_execution(execution_id)
                self._last_renew=time.monotonic()
                self.renewal_probe.begin()
            if not program.events:
                self.run(program.operations)
            else:
                try:
                    EventScheduler(self, program.events).run()
                except Exception as error:
                    event_failed = True
                    failure = error
        except Exception as error:
            failure = error
        finally:
            self.renewal_probe.end()
            finished.set()
            monitor.join(1)
            for address, capabilities in required.items():
                if "motor_de_passo" in capabilities:
                    try:
                        motor_de_passo.stop_stepper(address, adapter=self._modules)
                    except (OSError, LookupError, ValueError) as error:
                        cleanup_failed = True
                        if failure is None:
                            failure = error
            if hasattr(self._modules,'end_execution'):
                try: self._modules.end_execution()
                except (OSError,ValueError) as error:
                    cleanup_failed=True
                    if failure is None: failure=error
            # Qt does not use finish_native's DRM teardown. Release inference
            # before advertising an idle executor, so the next run cannot race
            # with cleanup of this session.
            if camera is not None and hasattr(camera, "close"):
                try:
                    camera.close()
                except Exception as error:
                    cleanup_failed = True
                    if failure is None:
                        failure = error
            if hasattr(self._display, "finish_native"):
                try:
                    self._display.finish_native()
                except Exception as error:
                    cleanup_failed = True
                    if failure is None:
                        failure = error
            self.recording = None
            self._capture = None
            if self._recording_directory is not None:
                self._recording_directory.cleanup()
                self._recording_directory = None
            with self._lock:
                self._state = "failed" if lost or cleanup_failed or event_failed or self._external_failure or (failure and not self._stop.is_set()) else "cancelled" if self._stop.is_set() else "completed"
                if hasattr(self._display, "clear_media"):
                    self._display.clear_media()
                else:
                    self._display.media = None
                if self._state == "completed":
                    self._completed_display = self._display.snapshot()
                    self._completed_display_until = time.monotonic() + 4
                self._error = None if self._state == "cancelled" else str(failure) if failure else self._error
                self._record_execution(
                    self._state,
                    program_id=program_id,
                    execution_id=execution_id,
                    error=self._error,
                    duration_seconds=round(max(0.0, time.monotonic() - self._started_at), 3),
                )
                self.data.finish()
                self._running = False
                self.view_changes.notify()
        if failure is not None:
            raise failure
        return execution_id
