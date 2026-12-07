"""Consultas aos pontos corporais estimados pelo HigherHRNet."""
import math
from threading import Lock
from weakref import WeakKeyDictionary

from runtime.context import native

_movement_lock = Lock()
_movements = WeakKeyDictionary()


def _gesture_visible(points: list[dict], gesture: str) -> bool:
    def hand_up(shoulder, wrist):
        if max(shoulder, wrist) >= len(points):
            return False
        arm, hand = points[shoulder], points[wrist]
        return (float(arm.get("confidence", 0)) >= .3 and
                float(hand.get("confidence", 0)) >= .3 and
                float(hand["y"]) < float(arm["y"]) - 5)
    left, right = hand_up(5, 9), hand_up(6, 10)
    return left and right if gesture == "both_hands_up" else left if gesture == "left_hand_up" else right


def movement_count(gesture: str) -> float:
    if gesture not in {"left_hand_up", "right_hand_up", "both_hands_up"}:
        raise ValueError("Gesto de pose inválido")
    camera = native().camera
    snapshot = camera.latest_pose_snapshot()
    stamp = snapshot["timestamp"]
    poses = snapshot["poses"]
    best = max(poses, key=lambda item: item.get("confidence", 0)) if poses else None
    visible = _gesture_visible(best.get("keypoints", []), gesture) if best else False
    with _movement_lock:
        per_camera = _movements.setdefault(camera, {})
        state = per_camera.setdefault(gesture, {"stamp": -1.0, "last": False, "initialized": False, "count": 0})
        if state["stamp"] != stamp:
            if stamp - state["stamp"] > 2:
                state.update(last=False, initialized=False, count=0)
            if state["initialized"] and not state["last"] and visible:
                state["count"] += 1
            state.update(stamp=stamp, last=visible, initialized=True)
        return float(state["count"])


def metric(field: str, point: int = 0, point_b: int = 0, point_c: int = 0,
           gesture: str = "left_hand_up") -> float | bool:
    if field not in {"count", "x", "y", "confidence", "angle", "gesture", "movement_count"} or any(
        not 0 <= index <= 16 for index in (point, point_b, point_c)
    ) or gesture not in {"left_hand_up", "right_hand_up", "both_hands_up"}:
        raise ValueError("Métrica de pose inválida")
    if field == "movement_count":
        return movement_count(gesture)
    if field == "gesture":
        movement_count(gesture)
    poses = native().camera.latest_poses()
    if field == "count":
        return float(len(poses))
    if not poses:
        return False if field == "gesture" else -1.0
    best = max(poses, key=lambda item: item.get("confidence", 0))
    keypoints = best.get("keypoints", [])
    def valid(index):
        if index >= len(keypoints):
            return None
        item = keypoints[index]
        return item if float(item.get("confidence", 0)) >= .3 else None

    if field == "gesture":
        return _gesture_visible(keypoints, gesture)
    selected = valid(point)
    if selected is None:
        return -1.0
    if field == "angle":
        middle = valid(point_b)
        end = valid(point_c)
        if middle is None or end is None:
            return -1.0
        # X/Y vêm em porcentagem de eixos com dimensões diferentes (640×480).
        ax = (float(selected["x"]) - float(middle["x"])) * 640 / 100
        ay = (float(selected["y"]) - float(middle["y"])) * 480 / 100
        bx = (float(end["x"]) - float(middle["x"])) * 640 / 100
        by = (float(end["y"]) - float(middle["y"])) * 480 / 100
        length = math.hypot(ax, ay) * math.hypot(bx, by)
        return round(math.degrees(math.acos(max(-1.0, min(1.0, (ax * bx + ay * by) / length)))), 2) if length else -1.0
    return float(selected[field]) * (100 if field == "confidence" else 1)
