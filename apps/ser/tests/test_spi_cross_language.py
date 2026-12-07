from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from adapters.raspberry_pi.spi_modules import encode
from runtime.modules.catalog import module_at, SPI_PROTOCOL_VERSION, CAPABILITY_BITS


@unittest.skipUnless(shutil.which('gcc'), 'gcc necessário para comparar o codec C e Python')
class SpiCrossLanguageTests(unittest.TestCase):
    def test_firmware_and_python_encode_same_bytes_and_define_same_modules(self):
        firmware = Path(__file__).resolve().parents[2] / 'modules'
        subprocess.run(['python3', str(firmware / 'generate_catalog.py'), '--check'],
                       check=True, capture_output=True)
        subprocess.run(['python3', str(firmware.parents[0] / 'ser/generate_catalog.py'), '--check'],
                       check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'ser-spi-vectors'
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(firmware / 'main'),
                            str(firmware / 'tests/test_vectors.c'), str(firmware / 'main/communication/frame.c'),
                            str(firmware / 'main/modules/catalog.c'), '-o', str(binary),
                            '-I', str(firmware / 'main/communication'), '-I', str(firmware / 'main/modules')],
                           check=True, capture_output=True)
            output = subprocess.run([str(binary)], check=True, capture_output=True).stdout
        expected = [encode(16, 110, (-32).to_bytes(4, 'big', signed=True)), encode(3, 254),
                    encode(3, 254, bytes([2, SPI_PROTOCOL_VERSION, 1, 0, 1, 2, 3, 4, 5, 6]), response=True)]
        offset = 0
        for frame in expected:
            length = output[offset]
            self.assertEqual(output[offset + 1:offset + 1 + length], frame)
            offset += length + 1
        catalog = bytearray()
        for address in range(49):
            try:
                module = module_at(address)
                catalog.extend([module.type_id, sum(CAPABILITY_BITS[item] for item in module.capabilities), module.infrared_channels])
            except ValueError:
                catalog.extend([0, 0, 0])
        self.assertEqual(output[offset:], bytes(catalog))
