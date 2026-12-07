import struct
from threading import Lock
import time
import zlib

from runtime.vision.catalog import VISION_MODES, VOC_CLASSES, coco_label_en, coco_label_pt


class SimulatedCamera:
    def __init__(self, model):
        self.model = model
        self._lock = Lock()
        self._available = True
        self._active_mode: str | None = None
        self._installed_modes = list(VISION_MODES)
        self._error: str | None = None
        self._stale_age: float | None = None
        self._load_delay_s = 0.0
        self._detections = [
            {
                "class_id": 0,
                "label": "pessoa",
                "label_en": "person",
                "label_pt": "pessoa",
                "confidence": 0.95,
                "box": {"x": 0.2, "y": 0.2, "width": 0.4, "height": 0.5},
            }
        ]
        self._detection_timestamp = time.monotonic()
        self._classifications = [{"class_id": 282, "label": "tabby, tabby cat", "confidence": 0.82}]
        self._segments = [{"class_id": 8, "label": "gato", "label_en": "cat", "area_percent": 25.0,
                           "area_px": 25600, "x": 50.0, "y": 50.0}]
        self._segment_mask = [[8 if x < 2 and y < 2 else 0 for x in range(4)] for y in range(4)]
        self._poses = [{"confidence": .9, "keypoints": [
            {"id": index, "x": 25.0 + index, "y": 30.0 + index, "confidence": .8}
            for index in range(17)]}]
        self._pose_timestamp = time.monotonic()
        self._conventional = {"color": {"present": True, "area": 12.0, "x": 50.0, "y": 50.0},
                              "line": {"present": True, "offset": -5.0},
                              "shape": {"present": True, "count": 1.0},
                              "motion": {"present": False, "intensity": 0.0}}
        self._codes = {"qr": [], "barcode": [], "aruco": []}

    def configure(self, values: dict) -> None:
        with self._lock:
            if "available" in values:
                self._available = bool(values["available"])
            if "installed_modes" in values:
                modes = list(values["installed_modes"])
                if any(mode not in VISION_MODES for mode in modes):
                    raise ValueError("Modo de visão inválido na configuração simulada")
                self._installed_modes = modes
            if "error" in values:
                self._error = None if values["error"] is None else str(values["error"])
            if "stale_age" in values:
                self._stale_age = None if values["stale_age"] is None else float(values["stale_age"])
            if "load_delay_s" in values:
                self._load_delay_s = max(0.0, float(values["load_delay_s"]))
            if "detections" in values:
                self._detection_timestamp = time.monotonic()
                parsed = []
                for item in values["detections"]:
                    class_id = int(item.get("class_id", 0))
                    raw = item.get("label")
                    box = item.get("box") or {}
                    parsed.append({
                        "class_id": class_id,
                        "label": coco_label_pt(class_id, raw),
                        "label_en": coco_label_en(class_id) or (str(raw) if raw else str(class_id)),
                        "label_pt": coco_label_pt(class_id, raw),
                        "confidence": float(item.get("confidence", 0.95)),
                        "box": {
                            "x": float(box.get("x", 0.2)),
                            "y": float(box.get("y", 0.2)),
                            "width": float(box.get("width", 0.4)),
                            "height": float(box.get("height", 0.5)),
                        },
                    })
                self._detections = parsed
            if "classifications" in values:
                self._classifications = [
                    {"class_id": int(item["class_id"]), "label": str(item["label"]),
                     "confidence": float(item["confidence"])}
                    for item in values["classifications"][:5]
                ]
            if "segments" in values:
                self._segments = [dict(item) for item in values["segments"]]
            if "segment_mask" in values:
                mask = [[int(item) for item in row] for row in values["segment_mask"]]
                if not mask or not mask[0] or any(len(row) != len(mask[0]) for row in mask):
                    raise ValueError("Máscara simulada inválida")
                self._segment_mask = mask
            if "poses" in values:
                self._poses = [dict(item) for item in values["poses"]]
                self._pose_timestamp = time.monotonic()
            if "conventional" in values:
                self._conventional = {key: dict(item) for key, item in values["conventional"].items()}
            if "codes" in values:
                self._codes = {kind: [dict(item) for item in values["codes"].get(kind, [])]
                               for kind in ("qr", "barcode", "aruco")}

    def capabilities(self) -> dict:
        with self._lock:
            return {
                "available": self._available,
                "active_mode": self._active_mode,
                "loading": False,
                "camera_fps": 0.0,
                "inference_fps": 0.0,
                "frame_id": 0,
                "result_age_ms": None,
                "installed_modes": list(self._installed_modes),
                "implemented_modes": list(VISION_MODES),
                "ready_modes": list(self._installed_modes) if self._available else [],
                "mode_status": {mode: {"installed": mode in self._installed_modes,
                                       "implemented": True,
                                       "ready": self._available and mode in self._installed_modes,
                                       "reason": None if self._available and mode in self._installed_modes else
                                       "Câmera indisponível" if not self._available else "Modelo não instalado"}
                                for mode in VISION_MODES},
                "models_dir": None,
                "error": self._error,
            }

    def status(self):
        return {"model": self.model, "simulated": True, **self.capabilities()}

    def ensure_mode(self, mode: str, cancel=None) -> None:
        if mode not in VISION_MODES:
            raise ValueError(f"Modo de visão inválido: {mode}")
        with self._lock:
            available = self._available
            installed = list(self._installed_modes)
            error = self._error
            delay = self._load_delay_s
        if not available:
            raise RuntimeError("Câmera simulada indisponível")
        if mode not in installed:
            raise RuntimeError(f"Modelo para modo '{mode}' ausente na simulação")
        if error:
            raise RuntimeError(error)
        if delay > 0:
            deadline = time.monotonic() + delay
            while time.monotonic() < deadline:
                if cancel is not None and cancel.is_set():
                    raise ValueError("Execução interrompida")
                time.sleep(0.01)
        if cancel is not None and cancel.is_set():
            raise ValueError("Execução interrompida")
        with self._lock:
            self._active_mode = mode

    def capture(self):
        with self._lock:
            if not self._available:
                raise RuntimeError("Câmera simulada indisponível")
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        width, height = 320, 240
        pixels = (b"\0" + b"\x70\x90\xb0" * width) * height
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))

    def capture_preview(self, width: int = 240, height: int = 180, max_bytes: int = 4200) -> tuple[bytes, str]:
        return self.capture(), "image/png"

    def latest_detections(self, max_age: float = 2.0) -> list[dict]:
        with self._lock:
            available = self._available
            error = self._error
            stale_age = self._stale_age
            detections = [dict(item) for item in self._detections]
        if not available:
            raise RuntimeError("Câmera simulada indisponível")
        if error:
            raise RuntimeError(error)
        if stale_age is not None and stale_age > max_age:
            raise RuntimeError("Leitura da câmera desatualizada")
        return detections

    def latest_object_snapshot(self, max_age: float = 2.0) -> dict:
        detections = self.latest_detections(max_age)
        with self._lock:
            return {"timestamp": self._detection_timestamp, "detections": detections}

    def detect(self):
        return self.latest_detections()

    def classify_region(self, x: float, y: float, width: float, height: float) -> list[dict]:
        if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
            raise ValueError("Região de classificação inválida")
        self.ensure_mode("classification")
        with self._lock:
            return [dict(item) for item in self._classifications]

    def latest_segments(self, max_age: float = 2.0) -> list[dict]:
        self.ensure_mode("segmentation")
        with self._lock:
            if self._stale_age is not None and self._stale_age > max_age:
                raise RuntimeError("Segmentação da câmera desatualizada")
            return [dict(item) for item in self._segments]

    def latest_segment_region(self, roi, max_age: float = 2.0) -> list[dict]:
        self.latest_segments(max_age)
        x, y, width, height = roi
        with self._lock:
            mask = [list(row) for row in self._segment_mask]
        image_height, image_width = len(mask), len(mask[0])
        x0, y0 = round(x * image_width / 100), round(y * image_height / 100)
        x1 = max(x0 + 1, round((x + width) * image_width / 100))
        y1 = max(y0 + 1, round((y + height) * image_height / 100))
        total = (x1 - x0) * (y1 - y0)
        segments = []
        for class_id, label_en, label_pt in VOC_CLASSES:
            if class_id == 0:
                continue
            points = [(xx, yy) for yy in range(y0, y1) for xx in range(x0, x1)
                      if mask[yy][xx] == class_id]
            if points:
                segments.append({"class_id": class_id, "label": label_pt, "label_en": label_en,
                                 "area_percent": len(points) * 100 / total, "area_px": len(points),
                                 "x": (sum(point[0] for point in points) / len(points) + .5) * 100 / image_width,
                                 "y": (sum(point[1] for point in points) / len(points) + .5) * 100 / image_height})
        return segments

    def latest_poses(self, max_age: float = 2.0) -> list[dict]:
        self.ensure_mode("poses")
        with self._lock:
            if self._stale_age is not None and self._stale_age > max_age:
                raise RuntimeError("Leitura de poses desatualizada")
            return [dict(item) for item in self._poses]

    def latest_pose_snapshot(self, max_age: float = 2.0) -> dict:
        poses = self.latest_poses(max_age)
        with self._lock:
            return {"timestamp": self._pose_timestamp, "poses": poses}

    def conventional_metric(self, kind: str, field: str):
        with self._lock:
            return self._conventional.get(kind, {}).get(field, False if field == "present" else -1.0)

    def read_codes(self, kind: str) -> list[dict]:
        with self._lock:
            if not self._available:
                raise RuntimeError("Câmera simulada indisponível")
            if self._error:
                raise RuntimeError(self._error)
            return [dict(item) for item in self._codes.get(kind, [])]

    def close(self) -> None:
        with self._lock:
            self._active_mode = None
