"""Consultas de detecção de objetos (NanoDet Plus PP / COCO) com semântica unificada."""
from runtime.vision.catalog import SELECTION_MODES, coco_label_pt, matches_coco_label


def _box_metrics(detection: dict) -> tuple[float, float, float]:
    box = detection.get("box") or {}
    x = float(box.get("x", 0.0))
    y = float(box.get("y", 0.0))
    width = max(0.0, float(box.get("width", 0.0)))
    height = max(0.0, float(box.get("height", 0.0)))
    center_x = min(max(x + width / 2.0, 0.0), 1.0)
    center_y = min(max(y + height / 2.0, 0.0), 1.0)
    area = min(max(width * height, 0.0), 1.0)
    return center_x, center_y, area


def filter_detections(detections: list[dict], label: str, min_confidence: float = 0.0) -> list[dict]:
    threshold = max(0.0, min(float(min_confidence), 100.0)) / 100.0
    return [
        item for item in detections
        if float(item.get("confidence", 0.0)) >= threshold and matches_coco_label(item, label)
    ]


def select_detection(
    detections: list[dict],
    label: str,
    selection: str = "best",
    min_confidence: float = 0.0,
) -> dict | None:
    if selection not in SELECTION_MODES:
        raise ValueError(f"Critério de seleção inválido: {selection}")
    matches = filter_detections(detections, label, min_confidence)
    if not matches:
        return None
    if selection == "first":
        return matches[0]
    if selection == "best":
        return max(matches, key=lambda item: float(item.get("confidence", 0.0)))
    if selection == "largest":
        return max(matches, key=lambda item: _box_metrics(item)[2])
    # "center": menor distância euclidiana até (0.5, 0.5)
    return min(
        matches,
        key=lambda item: ((_box_metrics(item)[0] - 0.5) ** 2 + (_box_metrics(item)[1] - 0.5) ** 2),
    )


def sees(detections: list[dict], label: str, min_confidence: float = 0.0) -> bool:
    return bool(filter_detections(detections, label, min_confidence))


def count(detections: list[dict], label: str, min_confidence: float = 0.0) -> int:
    return len(filter_detections(detections, label, min_confidence))


def metric(
    detections: list[dict],
    label: str,
    selection: str = "best",
    metric_name: str = "x",
    min_confidence: float = 0.0,
) -> float:
    if metric_name not in {"x", "y", "confidence", "area"}:
        raise ValueError(f"Métrica de objeto inválida: {metric_name}")
    item = select_detection(detections, label, selection, min_confidence)
    if item is None:
        return 0.0 if metric_name == "area" else -1.0
    center_x, center_y, area = _box_metrics(item)
    if metric_name == "x":
        return round(center_x * 100.0, 1)
    if metric_name == "y":
        return round(center_y * 100.0, 1)
    if metric_name == "area":
        return round(area * 100.0, 1)
    confidence = min(max(float(item.get("confidence", 0.0)), 0.0), 1.0)
    return round(confidence * 100.0, 1)


def list_labels(detections: list[dict], min_confidence: float = 0.0, limit: int = 64) -> list[str]:
    threshold = max(0.0, min(float(min_confidence), 100.0)) / 100.0
    filtered = [
        item for item in detections
        if float(item.get("confidence", 0.0)) >= threshold
    ]
    filtered.sort(key=lambda item: float(item.get("confidence", 0.0)), reverse=True)
    result = []
    for item in filtered[:max(0, min(limit, 64))]:
        raw = item.get("label_pt") or item.get("label_en") or item.get("label")
        class_id = int(item.get("class_id", -1))
        result.append(coco_label_pt(class_id, str(raw) if raw is not None else None))
    return result


def current_detections() -> list[dict]:
    from runtime.context import native
    cam = native().camera
    try:
        return cam.latest_detections(max_age=5.0) if hasattr(cam, "latest_detections") else cam.detect()
    except RuntimeError as error:
        if str(error) == "Leitura da câmera desatualizada":
            return []
        raise


def sees_label(label: str) -> bool:
    return sees(current_detections(), label, min_confidence=50.0)


def count_label(label: str) -> int:
    return count(current_detections(), label, min_confidence=50.0)


def metric_label(label: str, selection: str = "best", metric_name: str = "x") -> float:
    return metric(current_detections(), label, selection, metric_name, min_confidence=50.0)


def list_from_camera(min_confidence: float = 50.0) -> list[str]:
    return list_labels(current_detections(), min_confidence=min_confidence, limit=64)
