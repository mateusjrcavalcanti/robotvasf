"""Visão convencional leve sobre o fluxo YUV420 320×240 da Picamera2."""
import math
from threading import Lock

from runtime.context import native


_lock = Lock()
_cache = {}
_previous = {}


def measure(kind: str, metric: str, target: str = "", roi=(0, 0, 100, 100)) -> float | bool:
    if kind not in {"color", "line", "shape", "motion"}:
        raise ValueError("Algoritmo de visão convencional inválido")
    if metric not in {"present", "area", "x", "y", "offset", "count", "intensity"}:
        raise ValueError("Métrica de visão convencional inválida")
    if len(roi) != 4 or any(not math.isfinite(v) for v in roi):
        raise ValueError("Região de visão convencional inválida")
    x, y, width, height = roi
    if min(x, y) < 0 or min(width, height) <= 0 or x + width > 100 or y + height > 100:
        raise ValueError("Região de visão convencional inválida")
    camera = native().camera
    if hasattr(camera, "conventional_metric"):
        return camera.conventional_metric(kind, metric)
    frame, timestamp = camera.conventional_frame()
    key = (id(camera), kind, target, tuple(roi))
    with _lock:
        cached = _cache.get(key)
        if cached and timestamp - cached[0] < .12:
            result = cached[1]
        else:
            result = _analyze(frame, kind, target, roi, key, timestamp)
            _cache[key] = (timestamp, result)
            if len(_cache) > 64:
                _cache.pop(next(iter(_cache)))
    if metric == "present":
        return bool(result["present"])
    return float(result.get(metric, -1.0))


def _analyze(frame, kind, target, roi, key, timestamp):
    import cv2
    import numpy as np

    x, y, width, height = roi
    image_width = frame.shape[1]
    image_height = frame.shape[0] * 2 // 3
    x0 = round(x * image_width / 100)
    y0 = round(y * image_height / 100)
    x1 = max(x0 + 1, round((x + width) * image_width / 100))
    y1 = max(y0 + 1, round((y + height) * image_height / 100))
    gray = frame[:image_height, :][y0:y1, x0:x1]
    size = gray.size
    if kind == "motion":
        earlier = _previous.get(key)
        _previous[key] = (timestamp, gray.copy())
        if len(_previous) > 64:
            _previous.pop(next(iter(_previous)))
        if earlier is None or earlier[1].shape != gray.shape or timestamp - earlier[0] > 2:
            return {"present": False, "intensity": 0.0, "area": 0.0}
        changed = cv2.absdiff(gray, earlier[1]) > 22
        area = float(np.count_nonzero(changed)) * 100 / size
        return {"present": area >= 1.0, "intensity": area, "area": area}
    if kind == "line":
        polarity, limit = target.split(":", 1) if ":" in target else ("dark", target)
        if polarity not in {"dark", "light"}:
            raise ValueError("Polaridade de linha inválida")
        threshold = int(limit) if limit else 90
        if not 0 <= threshold <= 255:
            raise ValueError("Limiar de linha fora de 0 a 255")
        mask = gray < threshold if polarity == "dark" else gray > threshold
    elif kind == "color":
        colors = {"red": ((0, 10), (170, 179)), "green": ((35, 85),),
                  "blue": ((90, 135),), "yellow": ((20, 35),)}
        if target not in colors:
            raise ValueError("Cor desconhecida")
        rgb = cv2.cvtColor(frame, cv2.COLOR_YUV2RGB_I420)[y0:y1, x0:x1]
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        mask = np.zeros(gray.shape, dtype=bool)
        for low, high in colors[target]:
            mask |= (hsv[:, :, 0] >= low) & (hsv[:, :, 0] <= high)
        mask &= (hsv[:, :, 1] >= 65) & (hsv[:, :, 2] >= 50)
    else:
        if target not in {"circle", "rectangle", "triangle"}:
            raise ValueError("Forma desconhecida")
        edges = cv2.Canny(gray, 70, 150)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        found = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < size * .005:
                continue
            perimeter = cv2.arcLength(contour, True)
            vertices = len(cv2.approxPolyDP(contour, .035 * perimeter, True))
            matches = vertices == 3 if target == "triangle" else vertices == 4 if target == "rectangle" else vertices >= 7
            if matches:
                moments = cv2.moments(contour)
                if moments["m00"]:
                    found.append((area, moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]))
        if not found:
            return {"present": False, "count": 0.0, "area": 0.0, "x": -1.0, "y": -1.0}
        area, cx, cy = max(found)
        return {"present": True, "count": float(len(found)), "area": area * 100 / size,
                "x": (x0 + cx) * 100 / image_width, "y": (y0 + cy) * 100 / image_height}
    ys, xs = np.nonzero(mask)
    area = len(xs) * 100 / size
    present = area >= .5 and (kind != "line" or area <= 45)
    if not present:
        return {"present": False, "area": 0.0, "x": -1.0, "y": -1.0, "offset": -1.0}
    cx = (x0 + float(xs.mean())) * 100 / image_width
    cy = (y0 + float(ys.mean())) * 100 / image_height
    return {"present": True, "area": area, "x": cx, "y": cy, "offset": cx - (x + width / 2)}
