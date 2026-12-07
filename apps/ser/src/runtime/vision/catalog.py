"""Catálogo compartilhado de modos, modelos e classes de visão computacional."""
import os
from pathlib import Path

from runtime.vision.generated_catalog import (
    COCO_CLASSES,
    COCO_KEYPOINTS,
    FALLBACK_MODELS_DIR,
    MODE_CAPABILITIES,
    MODE_MODELS,
    MODELS_DIR,
    SELECTION_MODES,
    VISION_CATALOG_VERSION,
    VISION_MODES,
    VOC_CLASSES,
)

_COCO_BY_ID = {class_id: (en, pt) for class_id, en, pt in COCO_CLASSES}
_COCO_BY_EN = {en.casefold(): (class_id, pt) for class_id, en, pt in COCO_CLASSES}
_COCO_BY_PT = {pt.casefold(): (class_id, en) for class_id, en, pt in COCO_CLASSES}


def model_info(mode: str) -> dict | None:
    return MODE_MODELS.get(mode)


def model_file(mode: str) -> str | None:
    info = model_info(mode)
    return info["file"] if info else None


def resolve_model_path(mode: str) -> Path | None:
    if mode not in MODE_MODELS:
        raise ValueError(f"Modo de visão desconhecido: {mode}")
    if mode == "conventional":
        return None
    if mode == "objects":
        override = os.environ.get("ROBOTVASF_SER_IMX500_MODEL")
        if override:
            candidate = Path(override)
            if candidate.is_file():
                return candidate
    filename = model_file(mode)
    if not filename:
        return None
    search_dirs = []
    env_dir = os.environ.get("ROBOTVASF_SER_MODELS_DIR")
    if env_dir:
        search_dirs.append(Path(env_dir))
    search_dirs.extend((Path(MODELS_DIR), Path(FALLBACK_MODELS_DIR)))
    for directory in search_dirs:
        candidate = directory / filename
        if candidate.is_file():
            return candidate
    return None


def installed_modes() -> list[str]:
    modes = ["conventional"]
    for mode in VISION_MODES:
        if mode == "conventional":
            continue
        if resolve_model_path(mode) is not None:
            modes.append(mode)
    return modes


def coco_label_en(class_id: int) -> str | None:
    entry = _COCO_BY_ID.get(class_id)
    return entry[0] if entry else None


def coco_class_id(raw_label: str | None) -> int | None:
    """Converte o rótulo embutido no .rpk ao índice COCO contíguo do SPW."""
    if not raw_label:
        return None
    key = raw_label.strip().casefold()
    if key in _COCO_BY_EN:
        return _COCO_BY_EN[key][0]
    if key in _COCO_BY_PT:
        return _COCO_BY_PT[key][0]
    return None


def coco_label_pt(class_id: int, raw_label: str | None = None) -> str:
    if raw_label:
        normalized = raw_label.strip().casefold()
        if normalized in _COCO_BY_EN:
            return _COCO_BY_EN[normalized][1]
        if normalized in _COCO_BY_PT:
            return raw_label.strip()
    entry = _COCO_BY_ID.get(class_id)
    if entry:
        return entry[1]
    if raw_label and raw_label.strip() and raw_label.strip() != "-":
        return raw_label.strip()
    return str(class_id)


def normalize_coco_detection_label(class_id: int, raw_label: str | None = None) -> tuple[str | None, str]:
    """Retorna (en, pt) considerando labels embutidos no .rpk ou índice contíguo 0..79."""
    if raw_label:
        cleaned = raw_label.strip()
        if cleaned and cleaned != "-":
            en_key = cleaned.casefold()
            if en_key in _COCO_BY_EN:
                return cleaned, _COCO_BY_EN[en_key][1]
            return cleaned, cleaned
    entry = _COCO_BY_ID.get(class_id)
    if entry:
        return entry[0], entry[1]
    return None, str(class_id)


def matches_coco_label(detection: dict, wanted: str) -> bool:
    token = wanted.strip().casefold()
    if not token or token in {"qualquer", "any"}:
        return True
    class_id = detection.get("class_id")
    candidates = set()
    if class_id is not None:
        candidates.add(str(class_id).casefold())
        entry = _COCO_BY_ID.get(int(class_id)) if isinstance(class_id, int) else None
        if entry and not detection.get("label_en"):
            candidates.add(entry[0].casefold())
            candidates.add(entry[1].casefold())
    for key in ("label", "label_en", "label_pt"):
        value = detection.get(key)
        if isinstance(value, str) and value.strip():
            lowered = value.strip().casefold()
            candidates.add(lowered)
            if lowered in _COCO_BY_EN:
                candidates.add(_COCO_BY_EN[lowered][1].casefold())
            if lowered in _COCO_BY_PT:
                candidates.add(_COCO_BY_PT[lowered][1].casefold())
    return token in candidates
