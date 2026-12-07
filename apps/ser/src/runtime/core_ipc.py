"""Local state feed for the Qt interface and future SER services."""

import asyncio
import json
import time
from pathlib import Path

from runtime.ipc import StateJournal, UnixService


class CoreStateService:
    def __init__(self, path: Path, provider, view_provider=None, view_signal=None, timings=None):
        self.timings = timings
        self.provider = provider
        self.view_provider = view_provider
        self.view_signal = view_signal
        self.journal = StateJournal()
        self.ipc = UnixService("core", path, {
            "state.snapshot": self.snapshot,
            "state.wait": self.state_wait,
            "display.snapshot": self.display_snapshot,
            "display.wait": self.display_wait,
            "display.presented": self.display_presented,
            "events.since": self.events_since,
        })
        self._watch_task = None
        self._last_signature = None
        self._state_signature = None
        self._state_revision = 0
        self._sampled_at_ns = 0
        self._state_condition = asyncio.Condition()
        self._sample_lock = asyncio.Lock()

    async def open(self):
        await self.ipc.start()
        self.journal.generation = self.ipc.generation
        self._watch_task = asyncio.create_task(self._watch())
        return self

    async def close(self):
        if self.view_signal is not None:
            self.view_signal.notify()
        if self._watch_task is not None:
            self._watch_task.cancel()
            await asyncio.gather(self._watch_task, return_exceptions=True)
        await self.ipc.close()

    async def _sample(self):
        async with self._sample_lock:
            return await self._sample_locked()

    async def _sample_locked(self):
        sampled_at = time.monotonic_ns()
        state = await asyncio.to_thread(self.provider)
        if self.timings is not None:
            self.timings.observe('ui.status_sample', (time.monotonic_ns()-sampled_at)/1e6)
        # Metrics change continuously; events describe meaningful device state.
        watched = {key: state.get(key) for key in
                   ("execution", "display", "ble", "native_devices", "spw_connected", "bluetooth_connected", "wifi_network", "modules", "vision", "pairing", "library_revision", "errors_revision", "execution_revision", "settings_revision")}
        signature = json.dumps(watched, sort_keys=True, default=str)
        self.journal.state = state
        if signature != self._last_signature:
            self._last_signature = signature
            self.journal.publish("state.changed", watched, state=state)
        full_signature = json.dumps(state, sort_keys=True, default=str)
        self._sampled_at_ns = sampled_at
        if full_signature != self._state_signature:
            self._state_signature = full_signature
            async with self._state_condition:
                self._state_revision += 1
                self._state_condition.notify_all()
        return state

    async def _watch(self):
        while True:
            try:
                await self._sample()
            except Exception:
                pass  # A later snapshot retries; the API remains available.
            await asyncio.sleep(1)

    async def snapshot(self, _request):
        state = await self._sample()
        return {"state": state, "generation": self.journal.generation,
                "event_id": self.journal.revision}

    async def state_wait(self, request):
        after = request.body.get('after', -1)
        if type(after) is not int:
            raise ValueError('Revisão de estado inválida')
        if self._state_signature is None:
            await self._sample()
        if request.body.get('generation') != self.ipc.generation:
            after = -1
        async with self._state_condition:
            try:
                await asyncio.wait_for(self._state_condition.wait_for(lambda: self._state_revision != after),
                                       max(.01, min(20, request.deadline_ms / 1000 - .1)))
            except asyncio.TimeoutError:
                pass
        return {'state': self.journal.state, 'generation': self.ipc.generation,
                'state_revision': self._state_revision, 'sampled_at_ns': self._sampled_at_ns}

    async def display_snapshot(self, _request):
        if self.view_provider is not None:
            state = await asyncio.to_thread(self.view_provider)
        else:
            state = {key: self.journal.state.get(key) for key in ('execution', 'display', 'presenting')}
        return {'state': state, 'generation': self.journal.generation}

    async def display_presented(self, request):
        milliseconds=request.body.get('milliseconds')
        if type(milliseconds) not in (int,float) or not 0<=milliseconds<=5000:
            raise ValueError('Tempo de apresentação inválido')
        if self.timings is not None: self.timings.observe('display.notify_to_present',milliseconds)
        return {}

    async def display_wait(self, request):
        after = request.body.get('after', -1)
        if type(after) is not int:
            raise ValueError('Revisão visual inválida')
        if self.view_signal is None:
            return await self.display_snapshot(request)
        if request.body.get('generation') != self.ipc.generation:
            after = -1
        revision, changed_at = await asyncio.to_thread(self.view_signal.wait, after, min(20, request.deadline_ms / 1000 - .1))
        snapshot = await self.display_snapshot(request)
        return {**snapshot, 'view_revision': revision, 'changed_at_ns': changed_at}

    async def events_since(self, request):
        return self.journal.since(request.body.get("event_id"), request.body.get("generation"))
