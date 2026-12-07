import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from configure import validate


class LayoutTests(unittest.TestCase):
    def test_single_and_combined_layouts(self):
        self.assertEqual(validate('ambiental:3'), 'ambiental:3')
        self.assertEqual(validate('ambiental:3,infravermelho:8,motor_de_passo:16,servomotor:32'),
                         'ambiental:3,infravermelho:8,motor_de_passo:16,servomotor:32')
        self.assertEqual(validate('ambiental:3,infravermelho:8,infravermelho:9,motor_de_passo:16,servomotor:32'),
                         'ambiental:3,infravermelho:8,infravermelho:9,motor_de_passo:16,servomotor:32')

    def test_rejects_duplicate_or_incompatible_modules(self):
        for layout in ('', 'ambiental:8', 'ambiental:3,ambiental:4', 'padrao:1',
                       'infravermelho:8,infravermelho:9,infravermelho:10',
                       'servo:32', 'servomotor:32,servomotor:32', 'ambiental:3,',
                       'ambiental:3;servomotor:32'):
            with self.subTest(layout=layout), self.assertRaises(ValueError):
                validate(layout)
