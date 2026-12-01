from threading import Event, Lock, Thread, local
import time
import math
import operator
import random

from runtime.native.display import Display
from runtime.assets import assets
from runtime import context
from runtime.data import RuntimeData
from runtime.modules import ambiental, infravermelho, motor_de_passo, servomotor
from runtime.modules.catalog import module_at
from runtime.program import (
    DataRead, DataPublish, Program, SensorReading, NativeReading, Calculation, VariableRead, ProcedureValue, ShowText,
    ClearDisplay, DisplayMedia, DisplayPosition, DisplaySize, AudioAction, Wait, ModuleAction, Repeat, Forever, Condition, WaitUntil, Stop,
    VariableWrite, ProcedureCall, ProcedureReturn,
)


class ProgramNotFound(LookupError):
    pass


class ProcedureReturned(Exception):
    def __init__(self, value):
        self.value = value


class Executor:
    def __init__(self, display: Display, modules=None, asset_store=None) -> None:
        self.data = RuntimeData()
        self.assets = asset_store or assets
        self._playback_lock = Lock()
        self._capture_lock = Lock()
        self._capture = None
        self.recording = None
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
        self._variables = {}
        self._procedures = {}
        self._locals = local()
        self._value_lock = Lock()
        self._started_at = 0.0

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

    def value(self, value):
        if self._stop.is_set():
            raise ValueError(self._error or "Execução interrompida")
        if isinstance(value, DataRead):
            return self.data.read(self.value(value.channel), self.value(value.default))
        if isinstance(value, VariableRead):
            return self.variable(value.name)
        if isinstance(value, ProcedureValue):
            return self.call(value.name, value.arguments)
        if isinstance(value, NativeReading):
            if value.sensor == "microphone_peak":
                if self._capture is None:
                    raise ValueError("Capture o microfone antes de consultar o pico")
                return self._capture["peak"]
            reading = context.native().imu.read()[value.sensor]
            return reading[value.axis] if isinstance(reading, list) else reading
        if isinstance(value, SensorReading):
            if self._modules is None:
                raise ValueError("SPI indisponível")
            if value.sensor == "infrared":
                return infravermelho.detected(value.address, value.channel, adapter=self._modules)
            reader = {"temperature_c": ambiental.get_temperature,
                      "humidity_percent": ambiental.get_humidity,
                      "light_percent": ambiental.get_light}[value.sensor]
            return reader(value.address, adapter=self._modules)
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
            result = "".join(map(str, values))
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
        if depth > 20:
            raise ValueError("Programa excede a profundidade suportada")
        for operation in operations:
            if self._stop.is_set():
                raise ValueError(self._error or "Execução interrompida")
            if isinstance(operation, DataPublish):
                self.data.publish(self.value(operation.channel), self.value(operation.value))
            elif isinstance(operation, VariableWrite):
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
            elif isinstance(operation, ShowText):
                self._display.show_text(str(self.value(operation.text))[:512])
            elif isinstance(operation, ClearDisplay):
                self._display.show_text("")
            elif isinstance(operation, AudioAction):
                audio_lock = self._capture_lock if operation.operation == "audio.capture" else self._playback_lock
                if not audio_lock.acquire(blocking=False):
                    raise ValueError("Entrada/saída de áudio ocupada por outro evento")
                try:
                    audio = context.native().audio
                    if operation.operation == "audio.capture":
                        seconds = self.number(self.value(operation.seconds))
                        if not 0 < seconds <= 30:
                            raise ValueError("Captura fora de 0 a 30 segundos")
                        directory = self.assets.root.parent / "recordings"
                        directory.mkdir(parents=True, exist_ok=True)
                        target = directory / "capture.wav"
                        self.recording = None
                        self._capture = audio.capture(seconds, self._stop, target)
                        self.recording = target
                    elif operation.operation == "audio.tone":
                        audio.play_tone(cancel=self._stop)
                    else:
                        name = self.value(operation.file)
                        asset = next((item for item in self._active_program.assets if item.name == name), None)
                        if asset is None or not name.lower().endswith(".wav"):
                            raise ValueError("Áudio WAV não associado ao programa")
                        audio.play_file(self.assets.resolve(asset.sha256, name), self._stop)
                finally:
                    audio_lock.release()
            elif isinstance(operation, DisplayMedia):
                name = self.value(operation.file)
                asset = next((item for item in self._active_program.assets if item.name == name), None)
                if asset is None:
                    raise ValueError(f"Arquivo não associado ao programa: {name}")
                path = self.assets.resolve(asset.sha256, asset.name)
                kind = "image" if operation.operation == "display.show_image" else "video"
                if path.suffix not in ((".png", ".jpg", ".jpeg") if kind == "image" else (".mp4",)):
                    raise ValueError("Formato de mídia incompatível com o bloco")
                self._display.show_media(kind, asset.name, asset.sha256, operation.loop)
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
                if self._stop.wait(seconds):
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
            elif isinstance(operation, Condition):
                self.run(operation.body if self.value(operation.condition) else operation.otherwise, depth + 1)
            elif isinstance(operation, WaitUntil):
                while not self.value(operation.condition):
                    if self._stop.wait(.05):
                        raise ValueError(self._error or "Execução interrompida")
            elif self._modules is None:
                raise ValueError("SPI indisponível")
            elif operation.operation == "stepper.move":
                motor_de_passo.move_steps(operation.address, self.integer(self.value(operation.value)), adapter=self._modules)
            elif operation.operation == "stepper.stop":
                motor_de_passo.stop_stepper(operation.address, adapter=self._modules)
            else:
                servomotor.position_servo(operation.address, self.integer(self.value(operation.value)), adapter=self._modules)

    def stop(self):
        self._stop.set()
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
                    "stepper.move": "motor_de_passo", "stepper.stop": "motor_de_passo",
                    "servo.position": "servomotor",
                }.get(operation)
                if capability:
                    address = value["address"]
                    definition = module_at(address)
                    if capability not in definition.capabilities:
                        raise ValueError(f"0x{address:02X} não oferece {capability}")
                    if operation == "module.read" and value["sensor"] == "infrared":
                        channels = 2 if definition.name == "Padrão" else 1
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

    def upload(self, program: Program) -> int:
        self.requirements(program)
        for asset in program.assets:
            self.assets.resolve(asset.sha256, asset.name)
        with self._lock:
            self._program_id += 1
            self._program = program
            return self._program_id

    def prepare_start(self, program_id: int) -> int:
        with self._lock:
            if self._running:
                raise ValueError("Já existe execução ativa")
            if type(program_id) is not int or self._program is None or program_id != self._program_id:
                raise ProgramNotFound("Programa indisponível")
            program = self._program
            for asset in program.assets:
                self.assets.resolve(asset.sha256, asset.name)
            required = self.requirements(program)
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
            self._variables = dict.fromkeys(program.variables)
            self._capture = None
            self.recording = None
            self._procedures = {procedure.name: procedure for procedure in program.procedures}
            self._started_at = time.monotonic()
            if hasattr(self._display, "reset"):
                self._display.reset()
            self.data.start(self._execution_id)
            self._running = True
            self._state = "running"
            self._error = None
            self._external_failure = False
            self._stop.clear()
            if self._modules is not None and hasattr(self._modules, "cancel"):
                self._modules.cancel.clear()
            return self._execution_id

    def start(self, program_id: int) -> int:
        return self.execute_reserved(self.prepare_start(program_id))

    def execute_reserved(self, execution_id: int) -> int:
        with self._lock:
            if not self._running or execution_id != self._execution_id:
                raise ValueError("Execução não reservada")
            program = self._active_program
            required = self._required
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
        try:
            if not program.events:
                self.run(program.operations)
            else:
                errors = []
                def run_event(event):
                    try:
                        if event.event == "timer":
                            while not self._stop.is_set():
                                seconds = self.number(self.value(event.seconds))
                                if not 0 <= seconds <= 86400:
                                    raise ValueError("Temporizador fora de 0 a 86400 segundos")
                                if time.monotonic() - self._started_at > seconds:
                                    break
                                self._stop.wait(.02)
                        self.run(event.body)
                    except Exception as error:
                        if not self._stop.is_set():
                            errors.append(error)
                            self.stop()
                workers = [Thread(target=run_event, args=(event,), daemon=True) for event in program.events]
                for worker in workers:
                    worker.start()
                for worker in workers:
                    worker.join()
                if errors:
                    event_failed = True
                    failure = errors[0]
        except Exception as error:
            failure = error
        finally:
            finished.set()
            monitor.join(1)
            if hasattr(self._display, "media"):
                self._display.media = None
            for address, capabilities in required.items():
                if "motor_de_passo" in capabilities:
                    try:
                        motor_de_passo.stop_stepper(address, adapter=self._modules)
                    except (OSError, LookupError, ValueError) as error:
                        cleanup_failed = True
                        if failure is None:
                            failure = error
            with self._lock:
                self._state = "failed" if lost or cleanup_failed or event_failed or self._external_failure or (failure and not self._stop.is_set()) else "cancelled" if self._stop.is_set() else "completed"
                self._error = str(failure) if failure else self._error
                self.data.finish()
                self._running = False
        if failure is not None:
            raise failure
        return execution_id
