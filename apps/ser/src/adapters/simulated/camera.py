import struct
import zlib


class SimulatedCamera:
    def __init__(self, model):
        self.model = model

    def status(self):
        return {"model": self.model, "simulated": True, "available": True}

    def capture(self):
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        width, height = 320, 240
        pixels = (b"\0" + b"\x70\x90\xb0" * width) * height
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))

    def detect(self):
        return [{"class_id": 0, "confidence": .95,
                 "box": {"x": .2, "y": .2, "width": .4, "height": .5}}]
