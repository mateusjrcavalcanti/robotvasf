"""One-shot Pi probe: warm IMX500 under Qt, then attach DRM to that camera."""

import json
import faulthandler
import subprocess
import sys
import time
import urllib.request

from adapters.raspberry_pi.imx500_camera import Imx500Camera


def main():
    with urllib.request.urlopen("http://127.0.0.1:8000/api/status", timeout=5) as response:
        status = json.load(response)
    if status["execution"]["status"] == "running":
        raise RuntimeError("Pare o programa antes do teste de prévia")

    camera = Imx500Camera()
    kiosk_stopped = False
    try:
        started = time.monotonic()
        camera.ensure_mode("objects", native_preview=False)
        print(f"headless_ready_s={time.monotonic() - started:.2f}", flush=True)
        subprocess.run(["systemctl", "--no-ask-password", "stop", "robotvasf-ser-kiosk.service"],
                       check=True, timeout=20)
        kiosk_stopped = True
        state = {"camera": {"overlay": True}, "media": None, "text": None,
                 "position": "center", "x": 0, "y": 0, "width": 800, "height": 480}
        switched = time.monotonic()
        camera.attach_native_preview(lambda: state)
        print(f"drm_attach_s={time.monotonic() - switched:.2f}", flush=True)
        time.sleep(5)
        print(f"fps={camera.frame_rate()} capture_alive={camera._thread.is_alive()} "
              f"camera_started={camera._camera.started} error={camera.capabilities()['error']} "
              f"frames={len(camera._frame_times)}", flush=True)
        if camera.frame_rate() == 0:
            faulthandler.dump_traceback(file=sys.stdout)
    finally:
        camera.close()
        if kiosk_stopped:
            subprocess.run(["systemctl", "--no-ask-password", "start", "robotvasf-ser-kiosk.service"],
                           check=True, timeout=20)


if __name__ == "__main__":
    main()
