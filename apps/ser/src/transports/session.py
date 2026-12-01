import asyncio
from contextlib import suppress
from collections import OrderedDict
import hashlib
import json
import base64
import binascii

from runtime.executor import Program
from transports.framing import Receiver, frames, MAX_MESSAGE_BYTES, MAX_FRAGMENTS, FRAGMENT_TIMEOUT
from transports.pairing import pairing


class SerSession:
    def __init__(self, executor, modules):
        self.executor = executor
        self.modules = modules
        self.receiver = Receiver()
        self.ready = False
        self.sequence = 0
        self.events = asyncio.Queue(maxsize=128)
        self.execution = None
        self.replies = OrderedDict()
        self.generation = 0
        self.highest_identifier = 0
        self.asset_upload = None
        self.disconnected = asyncio.Event()
        self.data_publish_lock = asyncio.Lock()

    def pack(self, message):
        self.sequence = self.sequence % 65535 + 1
        return frames({"version": 1, **message}, self.sequence)

    async def run_program(self, program_id, execution_id):
        generation = self.generation
        try:
            await asyncio.to_thread(self.executor.execute_reserved, execution_id)
            result = {"type": "execution." + str(self.executor.status()["status"])}
            if self.executor.status()["error"]:
                result["message"] = self.executor.status()["error"]
        except Exception as error:
            state = self.executor.status()["status"]
            result = {"type": "execution.cancelled" if state == "cancelled" else "execution.failed", "message": str(error)}
        if self.ready and generation == self.generation:
            await self.publish_data()
            if self.ready and generation == self.generation:
                await self.events.put(self.pack({"reply_to": None, "program_id": program_id, "execution_id": execution_id, **result}))

    async def publish_data(self):
        generation = self.generation
        async with self.data_publish_lock:
            for item in self.executor.data.drain():
                if not self.ready or generation != self.generation:
                    return
                await self.events.put(self.pack({"reply_to": None, "type": "execution.data", **item}))

    async def monitor(self):
        previous = None
        tick = 0
        while True:
            if self.receiver.expire():
                await self.events.put(self.pack({"reply_to": None, "type": "protocol.error", "message": "Transferência expirada"}))
            if self.ready:
                await self.publish_data()
            tick = (tick + 1) % 10
            if self.ready and tick == 1:
                try:
                    inventory = await asyncio.to_thread(self.modules.inventory) if self.modules else []
                except (OSError, ValueError, LookupError):
                    inventory = []
                if inventory != previous:
                    previous = inventory
                    await self.events.put(self.pack({"reply_to": None, "type": "modules", "modules": inventory}))
            await asyncio.sleep(.05)

    async def close(self):
        self.disconnect()
        if self.execution:
            with suppress(Exception):
                await self.execution

    def disconnect(self):
        self.disconnected.set()
        if self.asset_upload is not None:
            self.asset_upload.abort()
            self.asset_upload = None
        self.generation += 1
        self.ready = False
        self.receiver.reset()
        if pairing.active is self:
            self.executor.stop()
            self.executor.data.finish(discard=True)
        pairing.clear(self)
        self.replies.clear()
        self.highest_identifier = 0
        while not self.events.empty():
            self.events.get_nowait()

    async def write(self, value: bytes) -> list[bytes]:
        generation = self.generation
        try:
            message = self.receiver.accept(value)
        except (ValueError, UnicodeError) as error:
            return self.pack({"reply_to": None, "type": "protocol.error", "message": str(error)})
        if message is None:
            return []
        identifier = message.get("id")
        fingerprint = hashlib.sha256(json.dumps(message, sort_keys=True).encode()).digest()
        if type(identifier) is int and identifier in self.replies:
            previous, reply = self.replies[identifier]
            if previous == fingerprint:
                return reply
            return self.pack({"reply_to": identifier, "type": "error", "message": "ID reutilizado com outro comando"})
        if type(identifier) is int and identifier <= self.highest_identifier:
            return self.pack({"reply_to": identifier, "type": "error", "message": "ID fora da janela de repetição"})
        try:
            if type(message.get("version")) is not int or message["version"] != 1 or type(identifier) is not int or not 1 <= identifier <= 4294967295:
                raise ValueError("Envelope inválido")
            kind, payload = message["type"], message.get("payload", {})
            if not isinstance(payload, dict):
                raise ValueError("Payload deve ser um objeto")
            if kind == "hello":
                pairing.request(self)
                result = {"type": "hello_ack", "requires_authorization": True,
                          "protocol_version": 1, "device": "RobotVASF SER",
                          "limits": {"frame_bytes": 20, "message_bytes": MAX_MESSAGE_BYTES,
                                     "fragments": MAX_FRAGMENTS, "fragment_timeout_seconds": FRAGMENT_TIMEOUT},
                          "data": {"input_channels": 32, "output_queue": 64, "string_bytes": 256},
                          "commands": ["execution.input", "asset.clear", "asset.begin", "asset.chunk", "asset.commit", "program.upload", "program.start", "program.stop", "execution.status", "modules.list"]}
            elif kind == "authorize":
                pairing.authorize(self, payload.get("pin"))
                self.ready = True
                result = {"type": "authorized", "modules": self.modules.inventory() if self.modules else []}
            elif not self.ready:
                raise ValueError("Sessão não iniciada")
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
            elif kind == "program.stop":
                self.executor.stop()
                result = {"type": "program.stopped", "execution": self.executor.status()}
            else:
                raise ValueError("Comando indisponível")
        except (ValueError, KeyError, TypeError, LookupError, OSError, ArithmeticError) as error:
            result = {"type": "error", "message": str(error)}
        reply = self.pack({"reply_to": identifier, **result})
        if type(identifier) is int and generation == self.generation:
            self.highest_identifier = max(self.highest_identifier, identifier)
            self.replies[identifier] = (fingerprint, reply)
            if len(self.replies) > 128:
                self.replies.popitem(last=False)
        return reply
