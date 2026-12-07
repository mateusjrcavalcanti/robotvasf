"""Bounded dispatch of event bodies; sensor subscriptions do not own threads."""
from concurrent.futures import ThreadPoolExecutor
import time

from runtime import context, learning
from runtime.event_state import Transition
from runtime.program import EventSource, Calculation, StepperReading


class EventScheduler:
    def __init__(self, executor, events):
        self.executor, self.events = executor, events
        self.fired = [False] * len(events)
        self.jobs = {}
        self.transitions = {}
        self.next_poll = {}
        self.deadlines = {}
        self.frames = {}
        self.resources = {}
        self.latest_presence = {}
        self.polls = {}
        self.metrics = {"evaluated": 0, "dispatched": 0, "busy_skipped": 0, "sensor_jobs_submitted": 0, "module_idle_skipped": 0}

    def run(self):
        executor = self.executor
        stop = executor._stop
        # At most four bodies run concurrently; each subscription has one in-flight body.
        pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ser-event")
        sensors = ThreadPoolExecutor(max_workers=3, thread_name_prefix="ser-sensor")
        from runtime.module_events import ModuleEvents
        module_events=ModuleEvents(executor,self.events)
        self.module_events=module_events
        try:
            while not stop.is_set():
                executor.progress()
                now = time.monotonic()
                for index, event in enumerate(self.events):
                    job = self.jobs.get(index)
                    if job is not None:
                        job.advance(pool, now, self.resources)
                        if job.finished:
                            self.jobs.pop(index)
                            job = None
                            if index in self.latest_presence:
                                job = EventFiber(executor, event.body, self.latest_presence.pop(index))
                                self.jobs[index] = job
                                self.metrics["dispatched"] += 1
                    if self.fired[index] and event.event in ("start", "timer"):
                        continue
                    if now < self.next_poll.get(index, 0) and index not in self.polls:
                        continue
                    interval = event.interval if event.event in ("change", "periodic") else .1 if event.event == "condition" else .05
                    if index in module_events.entries: interval=.01  # Drain local notifications; acquisition cadence belongs to firmware.
                    if index not in self.polls:
                        self.next_poll[index] = now + interval
                    ready = False
                    executor._locals.capture = {}
                    if event.event == "start":
                        ready = True
                    elif event.event == "timer":
                        seconds = executor.number(executor.value(event.seconds))
                        if not 0 <= seconds <= 86400:
                            raise ValueError("Temporizador fora de 0 a 86400 segundos")
                        ready = now - executor._started_at > seconds
                    elif event.event == "periodic":
                        deadline = self.deadlines.setdefault(index, now if event.initial else now + event.interval)
                        if now >= deadline:
                            self.deadlines[index] = now + event.interval
                            ready = True
                    else:
                        transition = self.transitions.get(index)
                        if transition is None:
                            counter = isinstance(event.condition, EventSource) and event.condition.resource not in ("ir_pair",) and event.condition.state not in ("ready", "available", "unavailable")
                            transition = Transition("change" if event.event == "change" else event.transition,
                                                    event.tolerance, 0 if counter else event.stable_seconds, event.initial)
                            if counter:
                                transition.initialized, transition.previous = True, 0
                            self.transitions[index] = transition
                        pending = self.polls.get(index)
                        if pending is None:
                            if index in module_events.entries and not module_events.ready(index,transition):
                                self.metrics['module_idle_skipped']+=1
                                continue
                            self.polls[index] = sensors.submit(self.acquire, index, event, transition)
                            self.metrics['sensor_jobs_submitted']+=1
                            continue
                        if not pending.done():
                            continue
                        self.polls.pop(index)
                        observed = pending.result()
                        if observed is None:
                            continue
                        current, snapshot, observed_at, filtered = observed
                        executor._locals.capture = snapshot
                        self.metrics["evaluated"] += 1
                        ready = True if filtered else transition.observe(current, observed_at)
                    if ready:
                        if job is not None:
                            if isinstance(event.condition, EventSource) and event.condition.resource in ("ir_pair","stepper"):
                                self.latest_presence[index] = dict(executor._locals.capture)
                                metric="presence_coalesced" if event.condition.resource=="ir_pair" else "state_coalesced"
                                self.metrics[metric] = self.metrics.get(metric, 0) + 1
                            else:
                                self.metrics["busy_skipped"] += 1
                        else:
                            self.jobs[index] = EventFiber(executor, event.body, dict(executor._locals.capture))
                            self.fired[index] = True
                            self.metrics["dispatched"] += 1
                if all(self.fired[i] for i, event in enumerate(self.events) if event.event in ("start", "timer")) and all(event.event in ("start", "timer") for event in self.events) and not self.jobs:
                    return
                stop.wait(.01)
        except Exception as error:
            message = str(error).split(" (bloco ", 1)[0]
            if not (stop.is_set() and message in ("Execução interrompida", "Motor interrompido", "Áudio interrompido", "Captura interrompida")):
                executor.stop()
                raise
        finally:
            module_events.close()
            executor._locals.capture = None
            sensors.shutdown(wait=True, cancel_futures=True)
            pool.shutdown(wait=True, cancel_futures=True)
            executor._event_metrics = dict(self.metrics)

    def acquire(self, index, event, transition):
        executor = self.executor
        executor._locals.capture = {}
        executor._locals.occurrence = {}
        filtered=False
        try:
            hardware=self.module_events.acquire(index,transition)
            if hardware is False: return None
            if hardware is not None:
                executor._locals.source_snapshots,filtered=hardware
            if event.event == "detect":
                current = executor.value(event.sensor)
            elif event.event in ("condition", "change"):
                serialized = str(event.condition)
                if "vision." in serialized or "camera." in serialized:
                    caps = executor._samples.read("camera-capabilities", context.native().camera_capabilities, .05)
                    frame = caps.get("frame_id", 0)
                    age = caps.get("result_age_ms")
                    if frame and (frame == self.frames.get(index) or age is not None and age > 5000):
                        return None
                    self.frames[index] = frame
                condition = event.condition
                if event.hysteresis and not filtered and isinstance(condition, Calculation) and condition.function in ("GT", "GTE", "LT", "LTE"):
                    measured = executor.number(executor.value(condition.values[0]))
                    limit = executor.number(executor.value(condition.values[1]))
                    above = condition.function in ("GT", "GTE")
                    if transition.initialized and bool(transition.previous):
                        limit += -event.hysteresis if above else event.hysteresis
                    current = measured > limit if above else measured < limit
                else:
                    current = executor.value(condition)
            else:
                with executor._capture_lock:
                    current = context.native().audio.capture(.25, executor._stop)["peak"] >= learning.SOUND_THRESHOLD
            source=event.condition
            if isinstance(source,EventSource) and source.resource=='stepper' and source.state in ('started','completed','stopped','changed') and current!=transition.previous:
                for metric in ('state','running','position'):
                    executor.value(StepperReading(operation='stepper.read',address=source.address,metric=metric))
            return current, dict(executor._locals.capture), time.monotonic(), filtered
        finally:
            executor._locals.capture = None
            executor._locals.occurrence = {}
            executor._locals.source_snapshots = {}


class EventFiber:
    """Suspend structured waits/loops without occupying an action worker."""
    def __init__(self, executor, body, snapshot):
        self.executor, self.snapshot = executor, snapshot
        self.iterator = self.steps(body)
        self.wake = 0
        self.job = None
        self.finished = False
        self.frames = []
        self.pending = None
        self.resource = None

    def steps(self, operations, depth=0):
        from runtime.program import Wait, Repeat, Forever, ForEach, Condition, WaitUntil, ProcedureCall, ProcedureReturn, Stop
        from runtime.executor import ProcedureReturned
        executor = self.executor
        if depth > 20:
            raise ValueError("Programa excede a profundidade suportada")
        for operation in operations:
            if executor._stop.is_set():
                return
            executor._locals.active_block_id = operation.block_id
            if isinstance(operation, Stop):
                executor.stop()
                return
            elif operation.operation == "stepper.stop":
                executor.run_occurrence([operation], self.snapshot, self.frames)
                executor._locals.occurrence = self.snapshot
                executor._locals.frames = self.frames
                yield ("wait", 0)
            elif isinstance(operation, ProcedureCall):
                yield from self.call(operation.name, operation.arguments, depth)
            elif isinstance(operation, ProcedureReturn):
                if not self.frames:
                    raise ValueError("Retorno fora de procedimento")
                if (yield from self.evaluate(operation.condition)):
                    raise ProcedureReturned((yield from self.evaluate(operation.value)))
            elif isinstance(operation, Wait):
                seconds = executor.number((yield from self.evaluate(operation.seconds)))
                if not 0 <= seconds <= 86400:
                    raise ValueError("Espera fora de 0 a 86400 segundos")
                yield ("wait", seconds)
            elif isinstance(operation, Repeat):
                times = executor.integer((yield from self.evaluate(operation.times)))
                if not 0 <= times <= 10000:
                    raise ValueError("Repetições fora do limite")
                for _ in range(times):
                    yield from self.steps(operation.body, depth + 1)
                    yield ("wait", .001)
            elif isinstance(operation, Forever):
                while True:
                    yield from self.steps(operation.body, depth + 1)
                    yield ("wait", .01)
            elif isinstance(operation, ForEach):
                items = yield from self.evaluate(operation.list)
                if not isinstance(items, list) or any(isinstance(item, list) for item in items):
                    raise ValueError("Lista inválida")
                for item in items:
                    executor.assign(operation.variable, item)
                    yield from self.steps(operation.body, depth + 1)
                    yield ("wait", .001)
            elif isinstance(operation, Condition):
                condition = yield from self.evaluate(operation.condition)
                yield from self.steps(operation.body if condition else operation.otherwise, depth + 1)
            elif isinstance(operation, WaitUntil):
                while not (yield from self.evaluate(operation.condition)):
                    yield ("wait", .05)
            else:
                changes = {}
                for field in type(operation).model_fields:
                    item = getattr(operation, field)
                    if operation.operation == "audio.capture_while" and field == "condition":
                        continue
                    if hasattr(item, "model_dump"):
                        changes[field] = yield from self.evaluate(item)
                yield ("action", operation.model_copy(update=changes))

    def call(self, name, arguments, depth):
        from runtime.executor import ProcedureReturned
        executor = self.executor
        procedure = executor._procedures.get(name)
        if procedure is None or len(arguments) != len(procedure.parameters):
            raise ValueError("Procedimento ou argumentos inválidos")
        if len(self.frames) >= 20:
            raise ValueError("Limite de chamadas de procedimento excedido")
        values = []
        for argument in arguments:
            values.append((yield from self.evaluate(argument)))
        self.frames.append(dict(zip(procedure.parameters, values)))
        try:
            try:
                yield from self.steps(procedure.body, depth + 1)
                return (yield from self.evaluate(procedure.return_value)) if procedure.returns else None
            except ProcedureReturned as returned:
                return returned.value
        finally:
            self.frames.pop()

    def evaluate(self, value):
        from runtime.program import ProcedureValue, Calculation
        executor = self.executor
        if isinstance(value, ProcedureValue):
            return (yield from self.call(value.name, value.arguments, 0))
        if not hasattr(value, "model_dump") or value.sample_source == "event":
            return executor.value(value)
        if isinstance(value, Calculation) and value.function in ("AND", "OR", "TERNARY"):
            first = yield from self.evaluate(value.values[0])
            if value.function == "AND":
                return bool(first) and bool((yield from self.evaluate(value.values[1])))
            if value.function == "OR":
                return bool(first) or bool((yield from self.evaluate(value.values[1])))
            return (yield from self.evaluate(value.values[1 if first else 2]))
        changes = {}
        for field in type(value).model_fields:
            item = getattr(value, field)
            if hasattr(item, "model_dump"):
                changes[field] = yield from self.evaluate(item)
            elif isinstance(item, list):
                resolved = []
                for child in item:
                    resolved.append((yield from self.evaluate(child)))
                changes[field] = resolved
        return executor.value(value.model_copy(update=changes))

    def advance(self, pool, now, resources):
        if self.finished or now < self.wake:
            return
        if self.job is not None:
            if not self.job.done():
                return
            try:
                self.job.result()
            finally:
                if self.resource is not None:
                    resources.pop(self.resource, None)
                    self.resource = None
            self.job = None
        executor = self.executor
        executor._locals.occurrence = self.snapshot
        executor._locals.frames = self.frames
        try:
            kind, value = self.pending if self.pending is not None else next(self.iterator)
            self.pending = None
            if kind == "wait":
                self.wake = now + value
            else:
                resource = ("motor", value.address) if value.operation in ("stepper.move", "stepper.turn", "stepper.run", "servo.position") else None
                if resource is not None and resource in resources:
                    self.pending = (kind, value)
                    return
                if resource is not None:
                    resources[resource] = self
                    self.resource = resource
                self.job = pool.submit(executor.run_occurrence, [value], self.snapshot, self.frames)
        except StopIteration:
            self.finished = True
        finally:
            executor._locals.occurrence = {}
            executor._locals.frames = []
