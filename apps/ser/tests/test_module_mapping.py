import copy
import tempfile
import unittest
from runtime.program import Program
from runtime.module_mapping import resolve_program, prepare_mapping, inventory_fingerprint
from runtime.executor import Executor
from runtime.native.display import WebDisplay
from adapters.simulated.modules import SimulatedModules
from runtime.assets import AssetStore


class ModuleMappingTests(unittest.TestCase):
    def setUp(self):
        self.modules = SimulatedModules()
        self.source = {
            'version': 1, 'module_mapping_key': 'test-project',
            'module_resources': [{'id': 'left', 'name': 'IR esquerdo', 'kind': 'infravermelho'},
                                 {'id': 'right', 'name': 'IR direito', 'kind': 'infravermelho'}],
            'module_bindings': {'left': {'address': 8, 'channel': 0}, 'right': {'address': 9, 'channel': 0}},
            'events': [{'event': 'change', 'stable_seconds': 0, 'condition': {
                'operation': 'event.source', 'resource': 'ir_pair', 'address': 'left', 'right_address': 'right'},
                'body': [{'operation': 'display.show_text', 'text': {
                    'operation': 'module.read', 'address': 'left', 'sensor': 'infrared', 'sample_source': 'event'}}]}]}

    def test_swaps_sides_without_mutating_portable_algorithm(self):
        original = copy.deepcopy(self.source)
        one = resolve_program(Program.model_validate(self.source), self.modules.inventory())
        self.source['module_bindings'] = {'left': {'address': 9}, 'right': {'address': 8}}
        two = resolve_program(Program.model_validate(self.source), self.modules.inventory())
        self.assertEqual(one.events[0].condition.address, 8)
        self.assertEqual(two.events[0].condition.address, 9)
        self.assertEqual(two.events[0].body[0].text.address, 9)
        self.assertEqual(original['events'], self.source['events'])

    def test_rejects_missing_incompatible_duplicate_and_invalid_channels(self):
        for bindings in [{}, {'left': {'address': 3}, 'right': {'address': 9}},
                         {'left': {'address': 8}, 'right': {'address': 8}},
                         {'left': {'address': 8, 'channel': 1}, 'right': {'address': 9}}]:
            with self.subTest(bindings=bindings), self.assertRaises(ValueError):
                resolve_program(Program.model_validate({**self.source, 'module_bindings': bindings}), self.modules.inventory())

    def test_one_two_channel_module_resolves_both_occurrence_readings(self):
        inventory = self.modules.inventory()
        next(item for item in inventory if item['address'] == 8)['infrared_channels'] = 2
        bindings = {'left': {'address': 8, 'channel': 0}, 'right': {'address': 8, 'channel': 1}}
        resolved = resolve_program(Program.model_validate({**self.source, 'module_bindings': bindings}), inventory)
        self.assertEqual(resolved.events[0].condition.left_channel, 0)
        self.assertEqual(resolved.events[0].condition.right_channel, 1)
        self.assertEqual(resolved.events[0].body[0].text.channel, 0)

    def test_same_program_accepts_other_addresses_without_uid_identity(self):
        self.modules.set_present(10, True)
        self.modules.set_present(11, True)
        self.source['module_bindings'] = {'left': {'address': 10}, 'right': {'address': 11}}
        inventory = self.modules.inventory()
        for item in inventory:
            item['uid'] = 'same-board'
        resolved = resolve_program(Program.model_validate(self.source), inventory)
        self.assertEqual(resolved.events[0].condition.right_address, 11)

    def test_rechecks_inventory_at_start_without_running_actuators(self):
        with tempfile.TemporaryDirectory() as directory:
            executor = Executor(WebDisplay(), self.modules, AssetStore(directory))
            self.source['module_inventory'] = inventory_fingerprint(self.modules.inventory())
            identifier = executor.upload(Program.model_validate(self.source))
            self.modules.set_present(8, False)
            with self.assertRaisesRegex(ValueError, 'inventário mudou'):
                executor.prepare_start(identifier)

    def test_saved_ser_profile_can_be_used_by_portable_python(self):
        with tempfile.TemporaryDirectory() as directory:
            prepare_mapping(Program.model_validate(self.source), self.modules.inventory(), directory)
            portable = {**self.source, 'module_bindings': {}}
            resolved = prepare_mapping(Program.model_validate(portable), self.modules.inventory(), directory)
            self.assertEqual(resolved.events[0].condition.address, 8)
            self.assertEqual(portable['module_bindings'], {})
        with tempfile.TemporaryDirectory() as another_ser:
            with self.assertRaisesRegex(ValueError, 'Associe'):
                prepare_mapping(Program.model_validate(portable), self.modules.inventory(), another_ser)

    def test_rejects_resource_kind_mismatch_in_a_block(self):
        self.source['events'][0]['body'] = [{'operation': 'servo.position', 'address': 'left', 'value': 90}]
        with self.assertRaisesRegex(ValueError, 'incompatível com o bloco'):
            resolve_program(Program.model_validate(self.source), self.modules.inventory())

    def test_unused_mapping_does_not_enter_execution(self):
        self.source['module_bindings']['unknown'] = {'address': 8}
        with self.assertRaisesRegex(ValueError, 'não declarado'):
            resolve_program(Program.model_validate(self.source), self.modules.inventory())
