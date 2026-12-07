import asyncio
import base64
import importlib.util
import os
import sys
import threading
import types
import unittest
from unittest.mock import MagicMock, patch

from adapters.raspberry_pi.imx500_camera import Imx500Camera
from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from adapters.simulated.imu import SimulatedImu
from adapters.simulated.modules import SimulatedModules
import time
from runtime import context
from runtime.executor import Executor, Program
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay
from runtime.vision import catalog, objects
from transports.framing import Receiver, frames
from transports.pairing import pairing
from transports.session import SerSession


class VisionTests(unittest.TestCase):
    def test_catalog_contains_80_coco_classes_and_four_neural_models(self):
        self.assertEqual(len(catalog.COCO_CLASSES), 80)
        self.assertEqual(len(catalog.COCO_KEYPOINTS), 17)
        self.assertEqual(len(catalog.VOC_CLASSES), 21)
        self.assertEqual(catalog.VISION_MODES, ("conventional", "objects", "poses", "classification", "segmentation"))
        self.assertEqual(catalog.coco_label_pt(0), "pessoa")
        self.assertEqual(catalog.coco_label_pt(39), "garrafa")
        self.assertEqual(catalog.coco_label_pt(79), "escova de dentes")

    def test_model_labels_use_canonical_coco_ids(self):
        # O NanoDet instalado contém lacunas COCO: bird=15, cat=16 no .rpk,
        # enquanto o catálogo de blocos usa bird=14, cat=15.
        self.assertEqual(catalog.coco_class_id("bird"), 14)
        self.assertEqual(catalog.coco_class_id("cat"), 15)
        self.assertEqual(catalog.coco_class_id("gato"), 15)
        self.assertIsNone(catalog.coco_class_id("-"))

    def test_classification_uses_embedded_imagenet_labels_and_skips_background(self):
        model = MagicMock()
        model.get_outputs.return_value = [MagicMock()]
        model.get_outputs.return_value[0].ravel.return_value = [0.05, 0.85, 0.10]
        model.network_intrinsics.labels = ["background", "1:bird", "2:tabby, tabby cat", "3:dog"]
        model.network_intrinsics.softmax = False
        result = Imx500Camera()._extract_classifications(model, {})
        self.assertEqual([item["label"] for item in result], ["tabby, tabby cat", "dog", "bird"])
        self.assertEqual(result[0]["class_id"], 1)
        self.assertAlmostEqual(result[0]["confidence"], 0.85)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy disponível no Pi")
    def test_segmentation_summarizes_voc_mask(self):
        import numpy as np
        model = MagicMock()
        model.get_outputs.return_value = [np.array([[0, 8], [8, 15]], dtype=np.uint8)]
        result, mask = Imx500Camera()._extract_segments(model, {})
        self.assertEqual(mask.shape, (2, 2))
        self.assertEqual([item["label"] for item in result], ["gato", "pessoa"])
        self.assertEqual(result[0]["area_percent"], 50.0)
        self.assertEqual(result[0]["x"], 50.0)
        self.assertEqual(result[0]["y"], 50.0)

    def test_classification_region_rejects_coordinates_outside_frame(self):
        camera = Imx500Camera()
        for region in ((0.8, 0.2, 0.3, 0.4), (0, 0, 0, 1), (-0.1, 0, 0.2, 0.2)):
            with self.assertRaisesRegex(ValueError, "Região de classificação inválida"):
                camera.classify_region(*region)

    def test_classification_reuses_recent_result_for_same_region(self):
        camera = Imx500Camera()
        model = MagicMock()
        device = MagicMock()
        device.sensor_resolution = (4056, 3040)
        with camera._state_lock:
            camera._mode = "classification"
            camera._imx500 = model
            camera._camera = device
            camera._snapshot = {"mode": "classification", "timestamp": time.monotonic(),
                                "classifications": [{"class_id": 1, "label": "gato", "confidence": .8}]}
        camera._classification_roi = (1014, 608, 2028, 1824)
        with patch.object(camera, "ensure_mode"):
            first = camera.classify_region(.25, .20, .50, .60)
            second = camera.classify_region(.25, .20, .50, .60)
        self.assertEqual(first, second)
        model.set_inference_roi_abs.assert_not_called()

    def test_model_switch_retries_only_inference_timeout_once(self):
        camera = Imx500Camera()
        with camera._state_lock:
            camera._mode = "objects"
        timeout = RuntimeError("IMX500 sem inferência disponível dentro do tempo limite")
        with patch.object(camera, "_ensure_mode_once", side_effect=[timeout, None]) as attempt:
            camera.ensure_mode("classification")
        self.assertEqual(attempt.call_count, 2)
        with patch.object(camera, "_ensure_mode_once", side_effect=timeout) as attempt:
            with self.assertRaises(RuntimeError):
                camera.ensure_mode("classification")
        self.assertEqual(attempt.call_count, 2)

    def test_classification_block_uses_simulated_camera_region(self):
        camera = SimulatedCamera("imx500")
        camera.configure({"classifications": [
            {"class_id": 285, "label": "Egyptian cat", "confidence": 0.8}]})
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1, "vision": {"mode": "classification"},
            "operations": [{"operation": "display.show_camera", "overlay": False},
                           {"operation": "display.show_text", "text": {
                "operation": "vision.classification.region",
                "x": 25, "y": 20, "width": 50, "height": 60,
            }}],
        })
        self.assertEqual(executor.vision_requirement(program), "classification")
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "Egyptian cat")
        self.assertIsNone(camera.capabilities()["active_mode"])

    def test_classification_metrics_and_top_list_use_same_roi(self):
        camera = SimulatedCamera("imx500")
        camera.configure({"classifications": [
            {"class_id": 285, "label": "Egyptian cat", "confidence": .8},
            {"class_id": 282, "label": "tabby, tabby cat", "confidence": .1}]})
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({"version": 1, "vision": {"mode": "classification"},
            "operations": [{"operation": "display.show_text", "text": {
                "operation": "vision.classification.metric", "metric": "top_confidence"}}]})
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "80.0")
        from runtime.vision.classification import metric_region
        self.assertEqual(metric_region("top_labels", count=2), ["Egyptian cat", "tabby, tabby cat"])
        self.assertTrue(metric_region("matches", "Egyptian cat"))
        self.assertEqual(metric_region("class_confidence", "tabby cat"), 10.0)

    def test_segmentation_block_reads_simulated_mask_metrics(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1, "vision": {"mode": "segmentation"},
            "operations": [{"operation": "display.show_text", "text": {
                "operation": "vision.segment.metric", "class_id": 8, "metric": "area_percent"}}],
        })
        self.assertEqual(executor.vision_requirement(program), "segmentation")
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "25.0")
        self.assertIsNone(camera.capabilities()["active_mode"])
        from runtime.vision.segmentation import dominant
        self.assertEqual(dominant(), "gato")
        from runtime.vision.segmentation import metric
        self.assertEqual(metric(8, "area_percent", (0, 0, 50, 50)), 100.0)
        self.assertEqual(metric(8, "area_percent", (50, 50, 50, 50)), 0.0)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy disponível no Pi")
    def test_segmentation_region_uses_roi_denominator_and_global_center(self):
        import numpy as np
        mask = np.array([[8, 8, 0, 0], [8, 8, 0, 0], [0, 0, 15, 15], [0, 0, 15, 15]], dtype=np.uint8)
        result = Imx500Camera._summarize_mask(mask, (0, 0, 50, 50))
        self.assertEqual(result[0]["area_percent"], 100.0)
        self.assertEqual(result[0]["area_px"], 4)
        self.assertEqual(result[0]["x"], 25.0)
        self.assertEqual(result[0]["y"], 25.0)

    def test_imx500_pose_postprocessor_flat_points_and_yx_boxes(self):
        model = MagicMock()
        model.get_outputs.return_value = [object(), object(), object()]
        points = [value for index in range(17) for value in (64.0 + index, 96.0 + index, .8)]
        postprocessor = MagicMock(return_value=([points, points], [.9, .7],
                                                [[48., 64., 240., 320.], [96., 128., 288., 384.]]))
        module = types.ModuleType('picamera2.devices.imx500.postprocess_highernet')
        module.postprocess_higherhrnet = postprocessor
        with patch.dict(sys.modules, {module.__name__: module}):
            poses = Imx500Camera()._extract_poses(model, {})
        self.assertEqual(len(poses), 2)
        self.assertEqual(len(poses[0]['keypoints']), 17)
        self.assertEqual(poses[0]['keypoints'][0], {'id': 0, 'x': 10., 'y': 20., 'confidence': .8})
        self.assertAlmostEqual(poses[0]['keypoints'][16]['x'], 12.5)
        self.assertEqual(poses[0]['box'], {'x': .1, 'y': .1, 'width': .4, 'height': .4})
        self.assertEqual(poses[1]['confidence'], .7)

    def test_imx500_pose_postprocessor_handles_empty_and_rejects_wrong_layout(self):
        model = MagicMock()
        model.get_outputs.return_value = [object(), object(), object()]
        module = types.ModuleType('picamera2.devices.imx500.postprocess_highernet')
        module.postprocess_higherhrnet = MagicMock(return_value=([], [], []))
        with patch.dict(sys.modules, {module.__name__: module}):
            self.assertEqual(Imx500Camera()._extract_poses(model, {}), [])
            module.postprocess_higherhrnet.return_value = ([[1., 2.]], [.9], [[0., 0., 1., 1.]])
            with self.assertRaisesRegex(RuntimeError, 'esperados 17 pontos'):
                Imx500Camera()._extract_poses(model, {})
        model.get_outputs.return_value = None
        self.assertIsNone(Imx500Camera()._extract_poses(model, {}))

    def test_pose_block_reads_simulated_keypoints(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1, "vision": {"mode": "poses"},
            "operations": [{"operation": "display.show_text", "text": {
                "operation": "vision.pose.metric", "metric": "x", "point": 0}}],
        })
        self.assertEqual(executor.vision_requirement(program), "poses")
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "25.0")
        self.assertIsNone(camera.capabilities()["active_mode"])

    def test_pose_angle_and_gesture_use_visible_points(self):
        from runtime.vision.poses import metric
        camera = SimulatedCamera("imx500")
        points = [{"x": 0, "y": 0, "confidence": 0} for _ in range(17)]
        points[5] = {"x": 30, "y": 50, "confidence": .9}  # ombro esquerdo
        points[7] = {"x": 30, "y": 30, "confidence": .9}  # cotovelo esquerdo
        points[9] = {"x": 50, "y": 30, "confidence": .9}  # punho esquerdo
        points[6] = {"x": 70, "y": 50, "confidence": .9}
        points[10] = {"x": 70, "y": 25, "confidence": .9}
        camera.configure({"poses": [{"confidence": .9, "keypoints": points}]})
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        self.assertEqual(metric("angle", 5, 7, 9), 90.0)
        self.assertTrue(metric("gesture", gesture="both_hands_up"))
        points[9]["confidence"] = .1
        camera.configure({"poses": [{"confidence": .9, "keypoints": points}]})
        self.assertEqual(metric("angle", 5, 7, 9), -1.0)
        self.assertFalse(metric("gesture", gesture="both_hands_up"))

    def test_pose_movement_counts_new_down_to_up_transition_only(self):
        from runtime.vision.poses import metric
        camera = SimulatedCamera("imx500")
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        def pose(wrist_y):
            points = [{"x": 0, "y": 0, "confidence": 0} for _ in range(17)]
            points[5] = {"x": 30, "y": 50, "confidence": .9}
            points[9] = {"x": 30, "y": wrist_y, "confidence": .9}
            return [{"confidence": .9, "keypoints": points}]
        camera.configure({"poses": pose(70)})
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 0)
        camera.configure({"poses": pose(25)})
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 1)
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 1)
        camera.configure({"poses": pose(20)})
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 1)
        camera.configure({"poses": pose(70)})
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 1)
        camera.configure({"poses": pose(25)})
        self.assertEqual(metric("movement_count", gesture="left_hand_up"), 2)

    def test_pose_angle_compensates_camera_aspect_ratio(self):
        from runtime.vision.poses import metric
        camera = SimulatedCamera("imx500")
        points = [{"x": 0, "y": 0, "confidence": 0} for _ in range(17)]
        points[5] = {"x": 60, "y": 60, "confidence": .9}
        points[7] = {"x": 50, "y": 50, "confidence": .9}
        points[9] = {"x": 57.5, "y": 36.6666667, "confidence": .9}
        camera.configure({"poses": [{"confidence": .9, "keypoints": points}]})
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        self.assertAlmostEqual(metric("angle", 5, 7, 9), 90.0, places=1)

    def test_conventional_color_block_runs_without_neural_model(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1, "vision": {"mode": "conventional"},
            "operations": [{"operation": "display.show_text", "text": {
                "operation": "vision.conventional.metric", "algorithm": "color",
                "metric": "area", "target": "red"}}],
        })
        self.assertIsNone(executor.vision_requirement(program))
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "12.0")

    def test_code_reader_uses_simulated_qr_without_neural_model(self):
        camera = SimulatedCamera("imx500")
        camera.configure({"codes": {"qr": [{"text": "SER-TESTE", "x": 42.0, "y": 55.0}]}})
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({"version": 1, "vision": {"mode": "conventional"},
            "operations": [{"operation": "display.show_text", "text": {
                "operation": "vision.code.read", "kind": "qr", "metric": "text"}}]})
        self.assertIsNone(executor.vision_requirement(program))
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "SER-TESTE")
        from runtime.vision.codes import read
        self.assertEqual(read("qr", "count"), 1.0)
        self.assertEqual(read("qr", "x"), 42.0)
        self.assertEqual(read("barcode", "text"), "")

    @unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"),
                         "OpenCV e NumPy disponíveis no Pi")
    def test_code_decoders_accept_synthetic_qr_aruco_and_empty_barcode(self):
        import cv2
        import numpy as np
        from runtime.vision.codes import _decode
        image = np.full((240, 320, 3), 255, dtype=np.uint8)
        qr = cv2.resize(cv2.QRCodeEncoder_create().encode("SER-123"), (160, 160),
                        interpolation=cv2.INTER_NEAREST)
        image[40:200, 80:240] = cv2.cvtColor(qr, cv2.COLOR_GRAY2BGR)
        frame = cv2.cvtColor(image, cv2.COLOR_BGR2YUV_I420)
        self.assertEqual(_decode(frame, "qr")[0]["text"], "SER-123")
        marker = cv2.aruco.generateImageMarker(
            cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 7, 160)
        image[:] = 255
        image[40:200, 80:240] = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
        frame = cv2.cvtColor(image, cv2.COLOR_BGR2YUV_I420)
        self.assertEqual(_decode(frame, "aruco")[0]["text"], "7")
        self.assertEqual(_decode(frame, "barcode"), [])
        left = ("0001101", "0011001", "0010011", "0111101", "0100011",
                "0110001", "0101111", "0111011", "0110111", "0001011")
        right = ("1110010", "1100110", "1101100", "1000010", "1011100",
                 "1001110", "1010000", "1000100", "1001000", "1110100")
        digits = "0123456789012"
        pattern = "101" + "".join(left[int(value)] for value in digits[1:7]) + "01010" + \
                  "".join(right[int(value)] for value in digits[7:]) + "101"
        image[:] = 255
        for index, bar in enumerate(pattern):
            if bar == "1":
                image[40:195, 65 + index * 2:67 + index * 2] = 0
        frame = cv2.cvtColor(image, cv2.COLOR_BGR2YUV_I420)
        self.assertIn(_decode(frame, "barcode")[0]["text"], (digits, digits[1:]))

    @unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"),
                         "OpenCV e NumPy disponíveis no Pi")
    def test_configurable_line_threshold_and_polarity(self):
        import cv2
        import numpy as np
        from runtime.vision.conventional import _analyze
        image = np.full((240, 320, 3), 255, dtype=np.uint8)
        image[:, 40:70] = 0
        frame = cv2.cvtColor(image, cv2.COLOR_BGR2YUV_I420)
        dark = _analyze(frame, "line", "dark:90", (0, 0, 100, 100), "dark-test", 1.0)
        light_on_white = _analyze(frame, "line", "light:90", (0, 0, 100, 100), "light-white-test", 1.0)
        image[:] = 0
        image[:, 40:70] = 255
        frame = cv2.cvtColor(image, cv2.COLOR_BGR2YUV_I420)
        light = _analyze(frame, "line", "light:90", (0, 0, 100, 100), "light-test", 1.0)
        self.assertTrue(dark["present"])
        self.assertLess(dark["offset"], -20)
        self.assertFalse(light_on_white["present"])
        self.assertTrue(light["present"])
        self.assertLess(light["offset"], -20)

    def test_tracking_reuses_id_and_reports_region_crossing_once_per_frame(self):
        from runtime.vision.tracking import metric
        camera = SimulatedCamera("imx500")
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        first_id = metric("person", "id")
        self.assertFalse(metric("person", "entered", (50, 0, 50, 100)))
        camera.configure({"detections": [{"class_id": 0, "label": "person", "confidence": .95,
                         "box": {"x": .32, "y": .2, "width": .4, "height": .5}}]})
        self.assertEqual(metric("person", "id"), first_id)
        self.assertTrue(metric("person", "entered", (50, 0, 50, 100)))
        self.assertGreater(metric("person", "dx"), 0)
        camera.configure({"detections": [{"class_id": 0, "label": "person", "confidence": .95,
                         "box": {"x": .32, "y": .2, "width": .4, "height": .5}}]})
        self.assertFalse(metric("person", "entered", (50, 0, 50, 100)))
        camera.configure({"detections": []})
        self.assertEqual(metric("person", "id"), -1.0)
        camera.configure({"detections": [{"class_id": 0, "label": "person", "confidence": .95,
                         "box": {"x": .34, "y": .2, "width": .4, "height": .5}}]})
        self.assertEqual(metric("person", "id"), first_id)

    def test_tracking_discards_stale_frames_and_recovers_without_false_motion(self):
        from runtime.vision.tracking import metric
        camera = SimulatedCamera("imx500")
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        self.assertGreater(metric("person", "id"), 0)
        camera.configure({"stale_age": 6.0})
        for field in ("id", "dx", "dy", "speed"):
            self.assertEqual(metric("person", field), -1.0)
        for field in ("entered", "exited"):
            self.assertFalse(metric("person", field))
        camera.configure({"stale_age": None, "detections": [
            {"class_id": 0, "confidence": .95, "box": {"x": .7, "y": .2, "width": .1, "height": .1}},
        ]})
        self.assertGreater(metric("person", "id"), 0)
        self.assertEqual(metric("person", "speed"), 0)
        self.assertFalse(metric("person", "entered", (50, 0, 50, 100)))
        camera.configure({"error": "Falha real da câmera"})
        with self.assertRaisesRegex(RuntimeError, "Falha real da câmera"):
            metric("person", "id")

    def test_object_selection_metrics_and_absence_semantics(self):
        detections = [
            {"class_id": 0, "confidence": 0.60, "box": {"x": 0.0, "y": 0.0, "width": 0.2, "height": 0.2}},
            {"class_id": 0, "confidence": 0.92, "box": {"x": 0.7, "y": 0.7, "width": 0.1, "height": 0.1}},
            {"class_id": 0, "confidence": 0.70, "box": {"x": 0.35, "y": 0.35, "width": 0.3, "height": 0.3}},
            {"class_id": 39, "confidence": 0.85, "box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.4}},
        ]
        self.assertTrue(objects.sees(detections, "pessoa", min_confidence=50.0))
        self.assertTrue(objects.sees(detections, "bottle", min_confidence=50.0))
        self.assertEqual(objects.count(detections, "person", min_confidence=50.0), 3)
        self.assertEqual(objects.count(detections, "qualquer", min_confidence=50.0), 4)
        self.assertEqual(objects.metric(detections, "pessoa", "best", "confidence", 50.0), 92.0)
        self.assertEqual(objects.metric(detections, "pessoa", "largest", "area", 50.0), 9.0)
        self.assertEqual(objects.metric(detections, "pessoa", "center", "x", 50.0), 50.0)
        self.assertEqual(objects.metric(detections, "pessoa", "first", "x", 50.0), 10.0)
        self.assertEqual(objects.list_labels(detections, min_confidence=65.0), ["pessoa", "garrafa", "pessoa"])

        self.assertFalse(objects.sees(detections, "gato", min_confidence=50.0))
        self.assertEqual(objects.count(detections, "gato", min_confidence=50.0), 0)
        self.assertEqual(objects.metric(detections, "gato", "best", "x", 50.0), -1.0)
        self.assertEqual(objects.metric(detections, "gato", "best", "confidence", 50.0), -1.0)
        self.assertEqual(objects.metric(detections, "gato", "best", "area", 50.0), 0.0)

    def test_program_without_vision_does_not_initialize_camera(self):
        camera = SimulatedCamera("imx500")
        camera.configure({"available": False})
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(WebDisplay())
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "display.show_text", "text": "sem visão"}],
        })
        self.assertIsNone(executor.vision_requirement(program))
        executor.start(executor.upload(program))
        self.assertIsNone(camera.capabilities()["active_mode"])

    def test_executor_runs_vision_object_metrics_and_list(self):
        camera = SimulatedCamera("imx500")
        camera.configure({
            "detections": [
                {"class_id": 0, "confidence": 0.88, "box": {"x": 0.4, "y": 0.3, "width": 0.2, "height": 0.4}},
                {"class_id": 39, "confidence": 0.62, "box": {"x": 0.1, "y": 0.2, "width": 0.1, "height": 0.2}},
            ]
        })
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "operations": [{
                "operation": "control.if",
                "condition": {"operation": "camera.sees", "label": "person"},
                "body": [{
                    "operation": "display.show_text",
                    "text": {"operation": "vision.object.metric", "label": "person", "selection": "best", "metric": "x"},
                }],
            }],
        })
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "50.0")
        self.assertIsNone(camera.capabilities()["active_mode"])

    def test_executor_rejects_mismatched_vision_mode_and_unavailable_or_stale_camera(self):
        camera = SimulatedCamera("imx500")
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(WebDisplay())

        bad_mode = Program.model_validate({
            "version": 1,
            "vision": {"mode": "poses"},
            "operations": [{"operation": "display.show_text", "text": {"operation": "camera.sees", "label": "person"}}],
        })
        with self.assertRaisesRegex(ValueError, "modo 'objects'"):
            executor.upload(bad_mode)

        valid = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "operations": [{"operation": "display.show_text", "text": {"operation": "camera.sees", "label": "person"}}],
        })
        program_id = executor.upload(valid)

        camera.configure({"available": False})
        with self.assertRaisesRegex(ValueError, "Câmera indisponível"):
            executor.prepare_start(program_id)

        camera.configure({"available": True, "installed_modes": ["conventional"]})
        with self.assertRaisesRegex(ValueError, "não instalado"):
            executor.prepare_start(program_id)

        camera.configure({"available": True, "installed_modes": ["conventional", "objects"], "stale_age": 6.0})
        executor.start(program_id)
        self.assertEqual(executor.status()["status"], "completed")

        camera.configure({"stale_age": None, "error": "Falha real da câmera"})
        with self.assertRaisesRegex(RuntimeError, "Falha real da câmera"):
            executor.start(program_id)

    def test_stop_cancels_slow_model_loading_without_blocking_prepare_start(self):
        camera = SimulatedCamera("imx500")
        camera.configure({"load_delay_s": 2.0})
        context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(WebDisplay())
        program = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "operations": [{"operation": "display.show_text", "text": {"operation": "camera.sees", "label": "person"}}],
        })
        execution_id = executor.prepare_start(executor.upload(program))
        errors = []

        def run():
            try:
                executor.execute_reserved(execution_id)
            except ValueError as error:
                errors.append(str(error))

        worker = threading.Thread(target=run)
        worker.start()
        executor.stop()
        worker.join(1.5)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)
        self.assertEqual(executor.status()["status"], "cancelled")

    def test_imx500_camera_reports_capabilities_lazily_without_hardware(self):
        cam = Imx500Camera()
        with patch.dict(os.environ, {"ROBOTVASF_SER_MODELS_DIR": "/nonexistent-models-dir"}):
            caps = cam.capabilities()
        self.assertIn("installed_modes", caps)
        self.assertIn("conventional", caps["installed_modes"])
        self.assertEqual(caps["implemented_modes"], ["conventional", "objects", "classification", "segmentation", "poses"])
        self.assertTrue(caps["mode_status"]["poses"]["implemented"])
        self.assertTrue(caps["mode_status"]["segmentation"]["implemented"])
        self.assertIsNone(caps["active_mode"])
        self.assertFalse(caps["loading"])

    def test_ble_session_supports_device_camera_detect(self):
        async def verify():
            camera = SimulatedCamera("imx500")
            camera.configure({
                "detections": [
                    {"class_id": 0, "confidence": 0.91, "box": {"x": 0.4, "y": 0.3, "width": 0.2, "height": 0.4}},
                ]
            })
            native = NativeDevices(SimulatedImu(), SimulatedAudio(), camera)
            session = SerSession(Executor(WebDisplay()), None, native=native)

            async def command(identifier, kind, payload):
                receiver = Receiver()
                result = None
                for packet in frames({"version": 1, "id": identifier, "type": kind, "payload": payload}, identifier):
                    for response in await session.write(packet):
                        result = receiver.accept(response)
                return result

            try:
                hello = await command(1, "hello", {})
                self.assertIn("device.camera.detect", hello["commands"])
                auth = await command(2, "authorize", {"pin": pairing.status()["pin"]})
                self.assertTrue(auth["vision"]["available"])
                reply = await command(3, "device.camera.detect", {})
                self.assertEqual(reply["type"], "device.camera.detect")
                self.assertEqual(reply["detections"], [{
                    "label": "pessoa",
                    "confidence": 91.0,
                    "x": 50.0,
                    "y": 50.0,
                    "box": {"x": 40.0, "y": 30.0, "width": 20.0, "height": 40.0},
                }])
                self.assertNotIn("image", reply)

                preview_reply = await command(4, "device.camera.detect", {"include_image": True})
                self.assertEqual(preview_reply["type"], "device.camera.detect")
                self.assertEqual(preview_reply["image"]["mime"], "image/png")
                self.assertTrue(base64.b64decode(preview_reply["image"]["data"]).startswith(b"\x89PNG\r\n\x1a\n"))
            finally:
                await session.close()

        asyncio.run(verify())

    def test_condition_events_trigger_on_rising_edge_for_modules_and_camera(self):
        modules = SimulatedModules()
        modules.configure(3, {"temperature_c": 22.0})
        camera = SimulatedCamera("imx500")
        camera.configure({"detections": []})
        display = WebDisplay()
        context.configure(modules, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display, modules)
        program = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "events": [
                {
                    "event": "condition",
                    "condition": {
                        "operation": "operator",
                        "function": "GT",
                        "values": [{"operation": "module.read", "address": 3, "sensor": "temperature_c"}, 25],
                    },
                    "body": [{"operation": "display.show_text", "text": "Quente!"}],
                },
                {
                    "event": "condition",
                    "condition": {"operation": "camera.sees", "label": "person"},
                    "body": [{"operation": "system.stop"}],
                },
            ],
        })
        self.assertEqual(executor.requirements(program), {3: {"ambiental"}})
        self.assertEqual(executor.vision_requirement(program), "objects")
        execution_id = executor.prepare_start(executor.upload(program))
        worker = threading.Thread(target=lambda: executor.execute_reserved(execution_id), daemon=True)
        worker.start()

        deadline = time.monotonic() + 3.0
        modules.configure(3, {"temperature_c": 28.0})
        while display.text != "Quente!" and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(display.text, "Quente!")

        camera.configure({"detections": [{"class_id": 0, "confidence": 0.9, "box": {"x": 0.2, "y": 0.2, "width": 0.2, "height": 0.2}}]})
        worker.join(timeout=3.0)
        self.assertFalse(worker.is_alive())

    def test_imx500_ensure_mode_raises_loop_error_without_deadlock(self):
        cam = Imx500Camera()
        fake_picam_cls = MagicMock()
        fake_camera = fake_picam_cls.return_value
        fake_camera.create_preview_configuration.return_value = {"main": {"size": (640, 480)}}
        fake_camera.capture_request.side_effect = RuntimeError("falha simulada no loop")

        fake_picam_mod = types.ModuleType("picamera2")
        fake_picam_mod.Picamera2 = fake_picam_cls

        with patch.dict(sys.modules, {"picamera2": fake_picam_mod}):
            with self.assertRaisesRegex(RuntimeError, "falha simulada no loop"):
                cam.ensure_mode("conventional")
        self.assertIsNone(cam.capabilities()["active_mode"])

    def test_imx500_capture_uses_active_loop_without_capture_array(self):
        cam = Imx500Camera()
        fake_request = MagicMock()
        fake_request.get_metadata.return_value = {}
        fake_request.save.side_effect = lambda stream, output, format=None: output.write(b"\x89PNG\r\n\x1a\nFAKE")

        fake_picam_cls = MagicMock()
        fake_camera = fake_picam_cls.return_value
        fake_camera.create_preview_configuration.return_value = {"main": {"size": (640, 480)}}
        fake_camera.capture_request.return_value = fake_request
        fake_camera.capture_array.side_effect = AssertionError("capture_array não deve ser chamado com loop ativo")

        fake_picam_mod = types.ModuleType("picamera2")
        fake_picam_mod.Picamera2 = fake_picam_cls

        with patch.dict(sys.modules, {"picamera2": fake_picam_mod}):
            try:
                cam.ensure_mode("conventional")
                png = cam.capture()
            finally:
                cam.close()

        self.assertEqual(png, b"\x89PNG\r\n\x1a\nFAKE")
        timing = cam.capabilities()["startup_timing"]
        self.assertEqual(timing["mode"], "conventional")
        self.assertGreaterEqual(timing["total_ms"], 0)
        self.assertGreaterEqual(timing["first_result_ms"], 0)
        fake_request.save.assert_called_once()
        call_args = fake_request.save.call_args
        self.assertEqual(call_args.args[0], "main")
        self.assertEqual(call_args.kwargs.get("format"), "png")
        fake_camera.capture_array.assert_not_called()

    def test_imx500_extract_objects_handles_normalization_xy_order_and_dash_labels(self):
        cam = Imx500Camera()
        intrinsics = types.SimpleNamespace(
            labels=["person", "-", "bottle"],
            bbox_normalization=True,
            bbox_order="xy",
        )
        imx500 = MagicMock()
        imx500.network_intrinsics = intrinsics
        imx500.get_input_size.return_value = (416, 416)
        imx500.get_outputs.return_value = (
            [[[41.6, 83.2, 208.0, 249.6], [0.0, 0.0, 100.0, 100.0], [10.0, 10.0, 50.0, 50.0]]],
            [[0.85, 0.90, 0.15]],
            [[0, 1, 2]],
        )
        imx500.convert_inference_coords.return_value = (64, 96, 160, 192)

        detections = cam._extract_objects(imx500, MagicMock(), {})
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0]["label"], "pessoa")
        self.assertAlmostEqual(detections[0]["confidence"], 0.85)
        self.assertEqual(detections[0]["box"], {"x": 0.1, "y": 0.2, "width": 0.25, "height": 0.4})
        passed_coords = imx500.convert_inference_coords.call_args[0][0]
        self.assertAlmostEqual(passed_coords[0], 0.2)
        self.assertAlmostEqual(passed_coords[1], 0.1)
        self.assertAlmostEqual(passed_coords[2], 0.6)
        self.assertAlmostEqual(passed_coords[3], 0.5)

    def test_imx500_exposes_canonical_id_and_preserves_model_id(self):
        imx500 = MagicMock()
        labels = ["-"] * 17
        labels[15] = "bird"
        labels[16] = "cat"
        imx500.network_intrinsics = types.SimpleNamespace(
            labels=labels, bbox_normalization=False, bbox_order="yx")
        imx500.get_outputs.return_value = (
            [[[0.1, 0.1, 0.5, 0.5], [0.2, 0.2, 0.6, 0.6]]],
            [[0.71, 0.84]], [[15, 16]],
        )
        imx500.convert_inference_coords.return_value = (64, 96, 160, 192)
        detections = Imx500Camera()._extract_objects(imx500, MagicMock(), {})
        self.assertEqual([(item["class_id"], item["model_class_id"], item["label"])
                          for item in detections], [(14, 15, "pássaro"), (15, 16, "gato")])

    def test_native_preview_uses_actual_drm_mode_after_kiosk_stops(self):
        with patch("adapters.raspberry_pi.imx500_camera.subprocess.run") as run:
            run.return_value.stdout = (
                "Connector 0 HDMI-A-1 (connected)\n"
                "  Crtc 3 (97) 1920x1080@60.00 preferred\n"
            )
            self.assertEqual(Imx500Camera._drm_display_size(), (1920, 1080))

    def test_imx500_capture_preview_uses_make_image_and_respects_max_bytes(self):
        cam = Imx500Camera()
        fake_img = MagicMock()
        fake_img.mode = "RGB"
        fake_img.size = (640, 480)
        resized_img = MagicMock()
        resized_img.mode = "RGB"
        resized_img.size = (240, 180)
        fake_img.resize.return_value = resized_img

        def save_jpeg(output, format=None, quality=None, optimize=None):
            payload = b"\xff\xd8\xff" + (b"Q" * (6000 if quality and quality > 40 else 1800)) + b"\xff\xd9"
            output.write(payload)

        resized_img.save.side_effect = save_jpeg

        fake_request = MagicMock()
        fake_request.get_metadata.return_value = {}
        fake_request.make_image.return_value = fake_img

        fake_picam_cls = MagicMock()
        fake_camera = fake_picam_cls.return_value
        fake_camera.create_preview_configuration.return_value = {"main": {"size": (640, 480)}}
        fake_camera.capture_request.return_value = fake_request

        fake_picam_mod = types.ModuleType("picamera2")
        fake_picam_mod.Picamera2 = fake_picam_cls

        with patch.dict(sys.modules, {"picamera2": fake_picam_mod}):
            try:
                cam.ensure_mode("conventional")
                preview = cam.capture_preview(width=240, height=180, max_bytes=4200)
            finally:
                cam.close()

        self.assertIsNotNone(preview)
        raw_bytes, mime = preview
        self.assertEqual(mime, "image/jpeg")
        self.assertLessEqual(len(raw_bytes), 4200)
        self.assertTrue(raw_bytes.startswith(b"\xff\xd8\xff"))
        fake_request.make_image.assert_called_with("main")
        fake_img.resize.assert_called_with((240, 180))
