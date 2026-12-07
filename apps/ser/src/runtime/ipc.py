"""Versioned local control channel for SER services.

Video frames never travel through this channel. The transport handles bounded
requests, replies, retries and state replay; resource ownership stays with the
service registered for each method.
"""

import asyncio
from collections import OrderedDict, deque
import json
import os
from pathlib import Path
import secrets
import struct
import time
from typing import Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field


PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 64 * 1024
MAX_PENDING_REPLIES = 128
MAX_EVENTS = 256


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol: Literal[1]
    request_id: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=32, pattern=r"^[a-z][a-z0-9_-]*$")
    method: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_.-]*$")
    execution_id: int | None = Field(default=None, ge=1)
    generation: str | None = Field(default=None, max_length=32)
    deadline_ms: int = Field(ge=1, le=60_000)
    body: dict = Field(default_factory=dict)


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    protocol: Literal[1] = 1
    request_id: str
    generation: str
    ok: bool
    body: dict = Field(default_factory=dict)
    error: dict[str, str] | None = None


def encode_frame(message: BaseModel | dict) -> bytes:
    data = json.dumps(message.model_dump(exclude_none=True) if isinstance(message, BaseModel) else message,
                      ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(data) > MAX_FRAME_BYTES:
        raise ValueError("Mensagem IPC excede 64 KiB")
    return struct.pack(">I", len(data)) + data


async def read_frame(reader: asyncio.StreamReader) -> dict:
    size = struct.unpack(">I", await reader.readexactly(4))[0]
    if size == 0 or size > MAX_FRAME_BYTES:
        raise ValueError("Tamanho de quadro IPC inválido")
    message = json.loads(await reader.readexactly(size))
    if not isinstance(message, dict):
        raise ValueError("Mensagem IPC deve ser um objeto")
    return message


Handler = Callable[[Request], Awaitable[dict]]


class UnixService:
    def __init__(self, name: str, path: Path, handlers: dict[str, Handler]):
        self.name = name
        self.path = Path(path)
        self.handlers = handlers
        self.generation = secrets.token_hex(8)
        self.server: asyncio.AbstractServer | None = None
        self._lock = asyncio.Lock()
        self._pending: dict[str, tuple[bytes, asyncio.Task[Reply]]] = {}
        self._replies: OrderedDict[str, tuple[bytes, Reply]] = OrderedDict()

    async def start(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            if not self.path.is_socket():
                raise ValueError("Caminho IPC ocupado por arquivo comum")
            try:
                _reader, writer = await asyncio.open_unix_connection(str(self.path))
            except (ConnectionRefusedError, FileNotFoundError):
                pass
            else:
                writer.close()
                await writer.wait_closed()
                raise RuntimeError("Serviço IPC já está ativo neste socket")
            self.path.unlink()
        self.server = await asyncio.start_unix_server(self._handle, str(self.path))
        os.chmod(self.path, 0o600)
        return self

    async def close(self):
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None
        if self.path.is_socket():
            self.path.unlink()

    async def _dispatch(self, request: Request) -> Reply:
        if request.generation is not None and request.generation != self.generation:
            return Reply(request_id=request.request_id, generation=self.generation, ok=False,
                         error={"code": "stale_generation", "message": "Serviço reiniciado; consulte o estado"})
        handler = self.handlers.get(request.method)
        if request.target != self.name or handler is None:
            return Reply(request_id=request.request_id, generation=self.generation, ok=False,
                         error={"code": "unknown_method", "message": "Comando IPC indisponível"})
        try:
            body = await asyncio.wait_for(handler(request), timeout=request.deadline_ms / 1000)
            if not isinstance(body, dict):
                raise ValueError("Resposta IPC deve ser um objeto")
            return Reply(request_id=request.request_id, generation=self.generation, ok=True, body=body)
        except asyncio.TimeoutError:
            return Reply(request_id=request.request_id, generation=self.generation, ok=False,
                         error={"code": "deadline_exceeded", "message": "Prazo do comando IPC excedido"})
        except Exception as error:
            return Reply(request_id=request.request_id, generation=self.generation, ok=False,
                         error={"code": "command_failed", "message": str(error)[:256]})

    async def _answer(self, request: Request, fingerprint: bytes) -> Reply:
        async with self._lock:
            cached = self._replies.get(request.request_id)
            if cached is not None:
                if cached[0] != fingerprint:
                    raise ValueError("ID de comando IPC reutilizado com conteúdo diferente")
                return cached[1]
            pending = self._pending.get(request.request_id)
            if pending is not None:
                if pending[0] != fingerprint:
                    raise ValueError("ID de comando IPC reutilizado com conteúdo diferente")
                task = pending[1]
            else:
                task = asyncio.create_task(self._dispatch(request))
                self._pending[request.request_id] = (fingerprint, task)
        try:
            reply = await asyncio.shield(task)
        finally:
            if task.done():
                async with self._lock:
                    if self._pending.get(request.request_id, (None, None))[1] is task:
                        self._pending.pop(request.request_id, None)
                        if not task.cancelled() and task.exception() is None:
                            self._replies[request.request_id] = (fingerprint, task.result())
                            self._replies.move_to_end(request.request_id)
                            while len(self._replies) > MAX_PENDING_REPLIES:
                                self._replies.popitem(last=False)
        return reply

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            message = await asyncio.wait_for(read_frame(reader), timeout=5)
            request = Request.model_validate(message)
            fingerprint = encode_frame(request)
            try:
                reply = await self._answer(request, fingerprint)
            except ValueError as error:
                reply = Reply(request_id=request.request_id, generation=self.generation, ok=False,
                              error={"code": "request_id_conflict", "message": str(error)})
            writer.write(encode_frame(reply))
            await writer.drain()
        except (OSError, ValueError, json.JSONDecodeError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()
            try: await writer.wait_closed()
            except OSError: pass


class UnixClient:
    def __init__(self, target: str, path: Path):
        self.target = target
        self.path = Path(path)
        self.generation: str | None = None

    async def call(self, method: str, body: dict | None = None, *, request_id: str | None = None,
                   execution_id: int | None = None, deadline_ms: int = 5000) -> dict:
        request = Request(protocol=PROTOCOL_VERSION, request_id=request_id or secrets.token_hex(12),
                          target=self.target, method=method, execution_id=execution_id,
                          generation=self.generation, deadline_ms=deadline_ms, body=body or {})
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(str(self.path)),
                                                timeout=deadline_ms / 1000)
        try:
            writer.write(encode_frame(request))
            await writer.drain()
            reply = Reply.model_validate(await asyncio.wait_for(read_frame(reader), timeout=deadline_ms / 1000 + 1))
        finally:
            writer.close()
            await writer.wait_closed()
        if reply.request_id != request.request_id:
            raise ValueError("Resposta IPC com ID divergente")
        if not reply.ok:
            if reply.error and reply.error.get("code") == "stale_generation":
                self.generation = reply.generation
            raise ValueError(reply.error.get("message", "Falha IPC") if reply.error else "Falha IPC")
        self.generation = reply.generation
        return reply.body


class StateJournal:
    """Bounded state log; an expired cursor requires a full snapshot."""

    def __init__(self, generation: str | None = None):
        self.generation = generation or secrets.token_hex(8)
        self.state: dict = {}
        self.revision = 0
        self.events = deque(maxlen=MAX_EVENTS)

    def publish(self, kind: str, body: dict, *, state: dict | None = None) -> dict:
        if state is not None:
            self.state = {**self.state, **state}
        self.revision += 1
        event = {"event_id": self.revision, "generation": self.generation,
                 "timestamp_monotonic_ns": time.monotonic_ns(), "kind": kind, "body": body}
        self.events.append(event)
        return event

    def since(self, event_id: int | None = None, generation: str | None = None) -> dict:
        if generation != self.generation or event_id is None or event_id < self.revision - len(self.events):
            return {"snapshot": dict(self.state), "event_id": self.revision,
                    "generation": self.generation, "events": []}
        return {"snapshot": None, "event_id": self.revision, "generation": self.generation,
                "events": [event for event in self.events if event["event_id"] > event_id]}
