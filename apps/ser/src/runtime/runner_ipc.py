"""IPC facade for the existing interpreter, initially usable in simulation."""

import asyncio
from pathlib import Path

from runtime.ipc import StateJournal, UnixClient, UnixService
from runtime.program import Program


class RunnerService:
    def __init__(self, executor, path: Path):
        self.executor = executor
        self.journal = StateJournal()
        self._task: asyncio.Task | None = None
        self.ipc = UnixService("runner", path, {
            "program.upload": self.upload,
            "program.start": self.start,
            "program.stop": self.stop,
            "execution.status": self.status,
            "execution.input": self.input,
            "execution.outputs": self.outputs,
            "events.since": self.events_since,
        })

    async def open(self):
        await self.ipc.start()
        return self

    async def close(self):
        self.executor.stop()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)
        await self.ipc.close()

    async def upload(self, request):
        program = Program.model_validate(request.body)
        program_id = await asyncio.to_thread(self.executor.upload, program)
        self.journal.publish("program.accepted", {"program_id": program_id})
        return {"program_id": program_id}

    async def start(self, request):
        program_id = request.body.get("program_id")
        execution_id = await asyncio.to_thread(self.executor.prepare_start, program_id)
        self.journal.publish("execution.started", {"execution_id": execution_id},
                             state={"execution": self.executor.status()})
        self._task = asyncio.create_task(self._execute(execution_id))
        return {"execution_id": execution_id}

    async def _execute(self, execution_id):
        try:
            await asyncio.to_thread(self.executor.execute_reserved, execution_id)
        except Exception:
            pass  # The executor records the terminal error in its status.
        state = self.executor.status()
        self.journal.publish(f"execution.{state['status']}", state,
                             state={"execution": state, "display": self.executor.display_status()[0]})

    async def stop(self, _request):
        self.executor.stop()
        return {"stopping": True, "execution": self.executor.status()}

    async def status(self, _request):
        return {"execution": self.executor.status(), "display": self.executor.display_status()[0]}

    async def input(self, request):
        item = self.executor.data.receive(request.execution_id,
                                          request.body["channel"], request.body["value_type"],
                                          request.body.get("value"))
        return {"accepted": item}

    async def outputs(self, _request):
        return {"items": self.executor.data.drain()}

    async def events_since(self, request):
        return self.journal.since(request.body.get("event_id"), request.body.get("generation"))


class RunnerClient:
    def __init__(self, path: Path):
        self.ipc = UnixClient("runner", path)

    async def upload(self, program: Program, *, request_id: str | None = None) -> int:
        reply = await self.ipc.call("program.upload", program.model_dump(exclude_none=True),
                                    request_id=request_id)
        return reply["program_id"]

    async def start(self, program_id: int, *, request_id: str | None = None) -> int:
        reply = await self.ipc.call("program.start", {"program_id": program_id},
                                    request_id=request_id)
        return reply["execution_id"]

    async def stop(self):
        return await self.ipc.call("program.stop")

    async def status(self):
        return await self.ipc.call("execution.status")

    async def outputs(self):
        return (await self.ipc.call("execution.outputs"))["items"]

    async def input(self, execution_id: int, channel: str, value_type: str, value):
        return await self.ipc.call("execution.input", {"channel": channel,
                                   "value_type": value_type, "value": value}, execution_id=execution_id)

    async def events_since(self, event_id: int | None = None, generation: str | None = None):
        return await self.ipc.call("events.since", {"event_id": event_id, "generation": generation})
