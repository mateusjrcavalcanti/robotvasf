"""Leitura sob demanda de QR, códigos de barras e marcadores ArUco."""
from threading import Lock

from runtime.context import native

_lock = Lock()
_cache = {}


def read(kind: str, metric: str = "text"):
    if kind not in {"qr", "barcode", "aruco"} or metric not in {"text", "count", "x", "y"}:
        raise ValueError("Consulta de código visual inválida")
    camera = native().camera
    if hasattr(camera, "read_codes"):
        items = camera.read_codes(kind)
    else:
        frame, stamp = camera.conventional_frame()
        key = (id(camera), kind)
        with _lock:
            cached = _cache.get(key)
            if cached and stamp - cached[0] < .2:
                items = cached[1]
            else:
                items = _decode(frame, kind)
                _cache[key] = (stamp, items)
                if len(_cache) > 12:
                    _cache.pop(next(iter(_cache)))
    if metric == "count":
        return float(len(items))
    if not items:
        return "" if metric == "text" else -1.0
    return items[0][metric]


def _decode(frame, kind: str) -> list[dict]:
    import cv2
    import numpy as np

    height = frame.shape[0] * 2 // 3
    width = frame.shape[1]
    image = cv2.cvtColor(frame, cv2.COLOR_YUV2BGR_I420)
    found = []

    def append(text, corners):
        if not text or corners is None:
            return
        points = np.asarray(corners).reshape(-1, 2)
        found.append({"text": str(text), "x": round(float(points[:, 0].mean()) * 100 / width, 2),
                      "y": round(float(points[:, 1].mean()) * 100 / height, 2)})

    if kind == "qr":
        ok, labels, corners, _ = cv2.QRCodeDetector().detectAndDecodeMulti(image)
        if ok and corners is not None:
            for label, points in zip(labels, corners):
                append(label, points)
    elif kind == "barcode":
        detector = cv2.barcode.BarcodeDetector()
        if hasattr(detector, "detectAndDecodeWithType"):
            ok, labels, _types, corners = detector.detectAndDecodeWithType(image)
            if ok and corners is not None:
                for label, points in zip(labels, corners):
                    append(label, points)
        else:
            label, corners, _straight = detector.detectAndDecode(image)
            if label and corners is not None:
                append(label, corners)
    else:
        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        corners, ids, _ = cv2.aruco.ArucoDetector(dictionary).detectMarkers(image)
        if ids is not None:
            for marker_id, points in zip(ids.ravel(), corners):
                append(str(int(marker_id)), points)
    return found
