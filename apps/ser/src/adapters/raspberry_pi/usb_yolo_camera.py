import os
from pathlib import Path
from threading import Lock


class UsbYoloCamera:
    def __init__(self):
        self._lock = Lock()
        self._model = None
        self.device = int(os.environ.get("ROBOTVASF_SER_USB_CAMERA", "0"))

    def status(self):
        return {"model": "USB + YOLO", "device": self.device,
                "device_present": Path(f"/dev/video{self.device}").exists(),
                "model_configured": bool(os.environ.get("ROBOTVASF_SER_YOLO_MODEL"))}

    def _frame(self):
        import cv2
        camera = cv2.VideoCapture(self.device)
        try:
            success, frame = camera.read()
            if not success:
                raise RuntimeError("Câmera USB indisponível")
            return frame
        finally:
            camera.release()

    def capture(self):
        import cv2
        with self._lock:
            success, data = cv2.imencode(".png", self._frame())
            if not success:
                raise RuntimeError("Falha ao codificar imagem USB")
            return data.tobytes()

    def detect(self):
        import cv2
        from ultralytics import YOLO
        model_path = os.environ.get("ROBOTVASF_SER_YOLO_MODEL")
        if not model_path or not Path(model_path).is_file():
            raise RuntimeError("Configure ROBOTVASF_SER_YOLO_MODEL com um modelo local")
        with self._lock:
            if self._model is None:
                self._model = YOLO(model_path)
            result = self._model.predict(self._frame(), verbose=False)[0]
            return [
                {"class_id": int(category), "confidence": float(score),
                 "box": {"x": float(box[0]), "y": float(box[1]),
                         "width": float(box[2] - box[0]), "height": float(box[3] - box[1])}}
                for box, score, category in zip(result.boxes.xyxyn.tolist(),
                                                result.boxes.conf.tolist(), result.boxes.cls.tolist())
            ]
