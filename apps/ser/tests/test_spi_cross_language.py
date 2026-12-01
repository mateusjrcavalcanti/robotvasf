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
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'ser-spi-vectors'
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(firmware / 'main'),
                            str(firmware / 'tests/test_vectors.c'), str(firmware / 'main/robotvasf_frame.c'),
                            str(firmware / 'main/robotvasf_module.c'), '-o', str(binary)], check=True, capture_output=True)
            output = subprocess.run([str(binary)], check=True, capture_output=True).stdout
        expected = (encode(1, 110, (-32).to_bytes(4, 'big', signed=True)) + encode(3, 254) +
                    encode(3, 254, bytes([2, SPI_PROTOCOL_VERSION, 1, 0, 1, 2, 3, 4, 5, 6])))
        self.assertEqual(output[:96], expected)
        catalog = bytearray()
        for address in range(49):
            try:
                module = module_at(address)
                catalog.extend([module.type_id, sum(CAPABILITY_BITS[item] for item in module.capabilities), module.infrared_channels])
            except ValueError:
                catalog.extend([0, 0, 0])
        self.assertEqual(output[96:], bytes(catalog))
