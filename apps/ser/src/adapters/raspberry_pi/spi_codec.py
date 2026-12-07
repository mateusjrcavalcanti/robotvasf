"""SPI v4: self-framed requests, bounded replies, session/sequence and CRC16."""
import binascii
from adapters.contracts import ModuleUnavailable

HEADER = 12
MAX_DATA = 28
MAX_FRAME = HEADER + MAX_DATA + 2
VERSION = 4
REQUEST = b'\xa5\x5a'
RESPONSE = b'\x5a\xa5'


def encode(address, function, data=b'', *, sequence=1, session=0, response=False):
    if not 1 <= address <= 255 or not 0 <= function <= 255 or len(data) > MAX_DATA or not 1 <= sequence <= 65535 or not 0 <= session <= 0xffffffff:
        raise ValueError('Quadro SPI inválido')
    body = (RESPONSE if response else REQUEST) + bytes([VERSION, address, function]) + sequence.to_bytes(2, 'big') + session.to_bytes(4, 'big') + bytes([len(data)]) + data
    return body + binascii.crc_hqx(body, 0xffff).to_bytes(2, 'big')


def decode(frame, address, function, *, sequence=1, session=0):
    if not HEADER + 2 <= len(frame) <= MAX_FRAME or frame[:2] != RESPONSE or frame[2:5] != bytes([VERSION, address, function]):
        raise ModuleUnavailable(f'Módulo 0x{address:02X} sem resposta SPI v4 válida')
    length = frame[11]
    end = HEADER + length
    if length > MAX_DATA or len(frame) < end + 2 or binascii.crc_hqx(frame[:end], 0xffff) != int.from_bytes(frame[end:end + 2], 'big'):
        raise ModuleUnavailable(f'CRC/tamanho SPI inválido em 0x{address:02X}')
    if frame[5:7] != sequence.to_bytes(2, 'big') or frame[7:11] != session.to_bytes(4, 'big'):
        raise ModuleUnavailable(f'Resposta SPI antiga/divergente em 0x{address:02X}')
    return frame[HEADER:end]
