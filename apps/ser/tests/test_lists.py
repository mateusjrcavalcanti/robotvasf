import unittest

from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from adapters.simulated.imu import SimulatedImu
from runtime import context
from runtime.executor import Executor, Program
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay


class ListTests(unittest.TestCase):
    def test_list_create_length_get_contains_and_for_each(self):
        display = WebDisplay()
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "variables": ["item", "total", "tem_b"],
            "operations": [
                {
                    "operation": "variable.set",
                    "name": "total",
                    "value": {
                        "operation": "list.length",
                        "list": {"operation": "list.create", "items": ["a", "b", "c"]},
                    },
                },
                {
                    "operation": "variable.set",
                    "name": "tem_b",
                    "value": {
                        "operation": "list.contains",
                        "list": {"operation": "list.create", "items": [1, "b", True]},
                        "item": 1,
                    },
                },
                {
                    "operation": "control.for_each",
                    "variable": "item",
                    "list": {"operation": "list.create", "items": ["x", "y"]},
                    "body": [
                        {
                            "operation": "display.show_text",
                            "text": {
                                "operation": "operator",
                                "function": "JOIN",
                                "values": [
                                    {"operation": "variable.get", "name": "item"},
                                    ":",
                                    {
                                        "operation": "list.get",
                                        "list": {"operation": "list.create", "items": [10, 20]},
                                        "index": 2,
                                    },
                                ],
                            },
                        }
                    ],
                },
            ],
        })
        executor.start(executor.upload(program))
        self.assertEqual(executor.variable("total"), 3)
        self.assertTrue(executor.variable("tem_b"))
        self.assertEqual(display.text, "y:20")

    def test_list_rejects_nested_lists_and_out_of_bounds_index(self):
        executor = Executor(WebDisplay())
        nested = Program.model_validate({
            "version": 1,
            "operations": [{
                "operation": "display.show_text",
                "text": {"operation": "list.create", "items": [{"operation": "list.create", "items": [1]}]},
            }],
        })
        with self.assertRaisesRegex(ValueError, "aninhadas"):
            executor.start(executor.upload(nested))

        oob = Program.model_validate({
            "version": 1,
            "operations": [{
                "operation": "display.show_text",
                "text": {"operation": "list.get", "list": {"operation": "list.create", "items": [10]}, "index": 2},
            }],
        })
        with self.assertRaisesRegex(ValueError, "limites"):
            executor.start(executor.upload(oob))

    def test_vision_object_list_integrates_with_for_each(self):
        camera = SimulatedCamera("imx500")
        camera.configure({
            "detections": [
                {"class_id": 0, "confidence": 0.90, "box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.3}},
                {"class_id": 39, "confidence": 0.75, "box": {"x": 0.5, "y": 0.2, "width": 0.1, "height": 0.2}},
                {"class_id": 15, "confidence": 0.30, "box": {"x": 0.5, "y": 0.5, "width": 0.1, "height": 0.1}},
            ]
        })
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "variables": ["obj"],
            "operations": [{
                "operation": "control.for_each",
                "variable": "obj",
                "list": {"operation": "vision.object.list", "min_confidence": 50},
                "body": [{"operation": "display.show_text", "text": {"operation": "variable.get", "name": "obj"}}],
            }],
        })
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "garrafa")
