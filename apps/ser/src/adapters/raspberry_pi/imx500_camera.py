import os
from pathlib import Path
import shutil
import subprocess
from threading import Lock


class Imx500Camera:
    def __init__(self):
        self._lock = Lock()

    def status(self):
        firmware = [Path("/lib/firmware/imx500_loader.fpk"), Path("/lib/firmware/imx500_firmware.fpk")]
        return {
            "model": "Raspberry Pi AI Camera IMX500",
            "firmware": {path.name: path.is_file() for path in firmware},
            "kernel_driver": Path("/sys/bus/i2c/drivers/imx500").exists(),
            "rpicam": shutil.which("rpicam-still") is not None,
        }

    def capture(self):
        with self._lock:
            result = subprocess.run([
                "rpicam-still", "--nopreview", "--timeout", "2000",
                "--width", "640", "--height", "480", "--encoding", "png", "--output", "-",
            ], capture_output=True, timeout=120, check=True)
            if not result.stdout.startswith(b"\x89PNG"):
                raise RuntimeError("Captura IMX500 não retornou uma imagem PNG")
            return result.stdout

    def detect(self):
        model = os.environ.get("ROBOTVASF_SER_IMX500_MODEL")
        if not model or not Path(model).is_file():
            raise RuntimeError("Configure ROBOTVASF_SER_IMX500_MODEL com um modelo SSD pós-processado .rpk")
        from picamera2 import Picamera2
        from picamera2.devices import IMX500
        with self._lock:
            imx500 = IMX500(model)
            camera = Picamera2(imx500.camera_num)
            try:
                camera.configure(camera.create_preview_configuration(main={"size": (640, 480)}))
                camera.start()
                for _ in range(60):
                    metadata = camera.capture_metadata()
                    outputs = imx500.get_outputs(metadata, add_batch=True)
                    if outputs is not None:
                        break
                else:
                    raise RuntimeError("IMX500 sem inferência disponível")
                if len(outputs) < 3:
                    raise RuntimeError("Modelo incompatível: esperado SSD com caixas, scores e classes")
                boxes, scores, classes = outputs[0][0], outputs[1][0], outputs[2][0]
                detections = []
                for box, score, category in zip(boxes, scores, classes):
                    if float(score) < .5:
                        continue
                    x, y, width, height = imx500.convert_inference_coords(box, metadata, camera)
                    detections.append({
                        "class_id": int(category), "confidence": float(score),
                        "box": {"x": x / 640, "y": y / 480,
                                "width": width / 640, "height": height / 480},
                    })
                return detections
            finally:
                camera.close()
