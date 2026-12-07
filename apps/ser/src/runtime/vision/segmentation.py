"""Consultas às métricas da máscara PASCAL VOC produzida pelo IMX500."""
from runtime.context import native


def metric(class_id: int, field: str, roi=(0, 0, 100, 100)) -> float | bool:
    if not 1 <= class_id <= 20:
        raise ValueError("Classe de segmentação fora de 1 a 20")
    if field not in {"present", "area_percent", "area_px", "x", "y"}:
        raise ValueError("Métrica de segmentação inválida")
    x, y, width, height = [float(value) for value in roi]
    if min(x, y) < 0 or min(width, height) <= 0 or x + width > 100 or y + height > 100:
        raise ValueError("Região de segmentação inválida")
    camera = native().camera
    segments = camera.latest_segments() if roi == (0, 0, 100, 100) else camera.latest_segment_region((x, y, width, height))
    segment = next((item for item in segments
                    if item["class_id"] == class_id), None)
    if field == "present":
        return segment is not None
    if segment is None:
        return -1.0 if field in {"x", "y"} else 0.0
    return float(segment[field])


def dominant() -> str:
    segments = native().camera.latest_segments()
    return str(max(segments, key=lambda item: float(item.get("area_percent", 0)))["label"]) if segments else ""
