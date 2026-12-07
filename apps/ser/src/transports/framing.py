"""Shared application framing for the SER GATT simulation."""
import json
import math
import time

MAX_MESSAGE_BYTES = 16384
MAX_FRAGMENTS = math.ceil(MAX_MESSAGE_BYTES / 13)
FRAGMENT_TIMEOUT = 45.0

SERVICE = "9bb70001-6e5f-4d42-9235-764173460001"
COMMAND = "9bb70002-6e5f-4d42-9235-764173460001"
EVENT = "9bb70003-6e5f-4d42-9235-764173460001"


MAX_FRAME_BYTES = 244


class Packets(list):
    """Fragments with local scheduling metadata, never added to the wire."""
    pass


def frames(message: dict, transfer: int, frame_bytes: int = 20) -> list[bytes]:
    data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode()
    if len(data) > MAX_MESSAGE_BYTES:
        raise ValueError("Mensagem excede o limite de 16384 bytes")
    if not 20 <= frame_bytes <= MAX_FRAME_BYTES:
        raise ValueError("Tamanho de quadro inválido")
    payload_bytes = frame_bytes - 7
    count = math.ceil(len(data) / payload_bytes)
    result = Packets([
        bytes([1]) + transfer.to_bytes(2, "big") + index.to_bytes(2, "big")
        + count.to_bytes(2, "big") + data[index * payload_bytes:(index + 1) * payload_bytes]
        for index in range(count)
    ])
    result.message, result.transfer, result.frame_bytes = message, transfer, frame_bytes
    return result


class Receiver:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self.transfer = None
        self.count = 0
        self.parts = []
        self.size = 0
        self.updated = None

    def expire(self):
        if self.updated is not None and self.clock() - self.updated >= FRAGMENT_TIMEOUT:
            self.reset()
            return True
        return False

    def accept(self, frame: bytes):
        expired = self.expire()
        if not 8 <= len(frame) <= MAX_FRAME_BYTES or frame[0] != 1:
            self.reset()
            raise ValueError("Quadro inválido")
        transfer = int.from_bytes(frame[1:3], "big")
        index = int.from_bytes(frame[3:5], "big")
        count = int.from_bytes(frame[5:7], "big")
        if expired and index != 0:
            raise ValueError("Transferência expirada")
        if index == 0:
            self.reset()
            self.transfer, self.count = transfer, count
        if transfer != self.transfer or count != self.count or index != len(self.parts) or not 1 <= count <= MAX_FRAGMENTS or index >= count:
            expected = (self.transfer, self.count, len(self.parts))
            self.reset()
            raise ValueError(
                f"Sequência inválida (transferência {transfer}, fragmento {index}/{count}; "
                f"esperado transferência={expected[0]}, total={expected[1]}, próximo={expected[2]})")
        self.parts.append(frame[7:])
        self.updated = self.clock()
        self.size += len(frame) - 7
        if self.size > MAX_MESSAGE_BYTES:
            self.reset()
            raise ValueError("Mensagem excede o limite de 16384 bytes")
        if len(self.parts) != count:
            return None
        data = b"".join(self.parts)
        self.reset()
        try:
            message = json.loads(data)
        except RecursionError:
            raise ValueError("Mensagem excede a profundidade JSON suportada") from None
        if not isinstance(message, dict):
            raise ValueError("Mensagem deve ser um objeto")
        return message
