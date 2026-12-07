"""Valores tipados SPW ↔ programa SER, isolados por execução."""
from collections import deque
import math
import re
from threading import Lock


def typed_value(channel, value, value_type=None):
    if not isinstance(channel, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,32}', channel):
        raise ValueError('Canal SER deve ter 1 a 32 letras ASCII, números, _, . ou -')
    kind = {str: 'string', int: 'number', float: 'number', bool: 'boolean', type(None): 'null'}.get(type(value))
    if kind is None or value_type is not None and value_type != kind:
        raise ValueError('Tipo de dado SER incompatível')
    if kind == 'number' and (not math.isfinite(value) or abs(value) > 1e12):
        raise ValueError('Número SER fora do limite')
    if kind == 'string' and len(value.encode('utf-8')) > 256:
        raise ValueError('Texto SER excede 256 bytes')
    return {'channel': channel, 'value_type': kind, 'value': value}


class RuntimeData:
    def __init__(self):
        self.lock = Lock()
        self.execution_id = None
        self.inputs = {}
        self.outputs = deque()
        self.sequence = 0
        self.input_sequence = 0

    def start(self, execution_id):
        with self.lock:
            self.execution_id = execution_id
            self.inputs.clear()
            self.outputs.clear()
            self.sequence = 0

    def finish(self, discard=False):
        with self.lock:
            self.execution_id = None
            self.inputs.clear()
            if discard:
                self.outputs.clear()

    def receive(self, execution_id, channel, value_type, value):
        if value_type not in ("string", "number", "boolean", "null"):
            raise ValueError("Tipo de dado SER inválido")
        item = typed_value(channel, value, value_type)
        with self.lock:
            if type(execution_id) is not int or execution_id != self.execution_id:
                raise ValueError('Execução SER não está ativa ou identificador divergente')
            if channel not in self.inputs and len(self.inputs) >= 32:
                raise ValueError('Limite de 32 canais de entrada SER')
            self.input_sequence += 1
            item = {**item, "sequence": self.input_sequence}
            self.inputs[channel] = item
        return item

    def read(self, channel, default=None):
        typed_value(channel, default)
        with self.lock:
            if self.execution_id is None:
                raise ValueError('Execução SER não está ativa')
            return self.inputs.get(channel, {'value': default})['value']

    def publish(self, channel, value):
        item = typed_value(channel, value)
        with self.lock:
            if self.execution_id is None:
                raise ValueError('Execução SER não está ativa')
            if len(self.outputs) >= 64:
                raise ValueError('Fila de saída SER cheia (64 valores); reduza a frequência de publicação')
            self.sequence += 1
            self.outputs.append({**item, 'execution_id': self.execution_id, 'sequence': self.sequence})

    def drain(self):
        with self.lock:
            items = list(self.outputs)
            self.outputs.clear()
            return items


# A exportação Python usa a mesma biblioteca, sem iniciar servidor BLE próprio.
_exported = RuntimeData()
read = _exported.read
publish = _exported.publish
