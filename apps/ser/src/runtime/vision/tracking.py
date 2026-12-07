"""Associação temporal simples de detecções COCO entre quadros novos."""
import math
from threading import Lock
from weakref import WeakKeyDictionary

from runtime.context import native
from runtime.vision.objects import filter_detections

_lock = Lock()
_states = WeakKeyDictionary()


def _center(item):
    box = item.get("box") or {}
    return float(box.get("x", 0)) + float(box.get("width", 0)) / 2, \
        float(box.get("y", 0)) + float(box.get("height", 0)) / 2


def _update(state, snapshot):
    stamp = float(snapshot["timestamp"])
    if state["stamp"] == stamp:
        return
    old = state["tracks"] if 0 < stamp - state["stamp"] <= 2 else []
    if not old and stamp - state["stamp"] > 2:
        state["next_id"] = 1
    unmatched = set(range(len(old)))
    tracks = []
    for item in snapshot["detections"]:
        x, y = _center(item)
        class_id = item.get("class_id")
        candidates = [(math.hypot(x - old[index]["x"], y - old[index]["y"]), index)
                      for index in unmatched if old[index]["class_id"] == class_id
                      and stamp - old[index]["last_seen"] <= 1]
        distance, matched = min(candidates, default=(math.inf, -1))
        if distance <= .18:
            prior = old[matched]
            unmatched.remove(matched)
            elapsed = stamp - prior["last_seen"]
            track_id, dx, dy = prior["id"], (x - prior["x"]) * 100, (y - prior["y"]) * 100
            previous = (prior["x"], prior["y"])
            speed = math.hypot(dx, dy) / elapsed if elapsed > 0 else 0.0
        else:
            track_id = state["next_id"]
            state["next_id"] += 1
            dx = dy = speed = 0.0
            previous = None
        tracks.append({"id": track_id, "class_id": class_id, "item": item,
                       "x": x, "y": y, "previous": previous, "dx": dx, "dy": dy,
                       "speed": speed, "visible": True, "last_seen": stamp})
    for index in unmatched:
        if stamp - old[index]["last_seen"] <= 1:
            tracks.append({**old[index], "visible": False})
    state["tracks"] = tracks
    state["stamp"] = stamp


def metric(label: str, field: str, roi=(0, 0, 100, 100)) -> float | bool:
    if field not in {"id", "dx", "dy", "speed", "entered", "exited"}:
        raise ValueError("Métrica de rastreamento inválida")
    x, y, width, height = [float(v) for v in roi]
    if min(x, y) < 0 or min(width, height) <= 0 or x + width > 100 or y + height > 100:
        raise ValueError("Região de rastreamento inválida")
    camera = native().camera
    try:
        snapshot = camera.latest_object_snapshot()
    except RuntimeError as error:
        if str(error) != "Leitura da câmera desatualizada":
            raise
        with _lock:
            _states.pop(camera, None)
        return False if field in {"entered", "exited"} else -1.0
    with _lock:
        state = _states.setdefault(camera, {"stamp": -1.0, "next_id": 1, "tracks": []})
        _update(state, snapshot)
        matching = [track for track in state["tracks"]
                    if track["visible"] and filter_detections([track["item"]], label, 50)]
        if not matching:
            return False if field in {"entered", "exited"} else -1.0
        track = max(matching, key=lambda item: float(item["item"].get("confidence", 0)))
        if field in {"entered", "exited"}:
            previous = track["previous"]
            if previous is None:
                return False
            inside = lambda px, py: x <= px * 100 <= x + width and y <= py * 100 <= y + height
            was_inside, is_inside = inside(*previous), inside(track["x"], track["y"])
            return (not was_inside and is_inside) if field == "entered" else (was_inside and not is_inside)
        return float(track[field])
