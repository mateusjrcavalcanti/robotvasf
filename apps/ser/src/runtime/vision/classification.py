"""Consultas de classificação ImageNet na região selecionada da IMX500."""
from runtime.context import native


def top_region(x: float, y: float, width: float, height: float) -> str:
    """Retorna a classe mais pontuada dentro de uma região em porcentagem."""
    values = (x, y, width, height)
    if any(not 0 <= value <= 100 for value in values) or x + width > 100 or y + height > 100:
        raise ValueError("Região de classificação fora da imagem")
    camera = native().camera
    if not hasattr(camera, "classify_region"):
        raise ValueError("Classificação indisponível nesta câmera")
    results = camera.classify_region(x / 100, y / 100, width / 100, height / 100)
    return str(results[0]["label"]) if results else ""


def metric_region(metric: str, target: str = "", count: int = 5,
                  x: float = 25, y: float = 20, width: float = 50, height: float = 60):
    if metric not in {"top_label", "top_confidence", "matches", "class_confidence", "top_labels"}:
        raise ValueError("Métrica de classificação inválida")
    if not 1 <= count <= 5:
        raise ValueError("Quantidade de classes fora de 1 a 5")
    values = (x, y, width, height)
    if any(not 0 <= value <= 100 for value in values) or width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
        raise ValueError("Região de classificação fora da imagem")
    results = native().camera.classify_region(x / 100, y / 100, width / 100, height / 100)
    if metric == "top_label":
        return str(results[0]["label"]) if results else ""
    if metric == "top_confidence":
        return round(float(results[0]["confidence"]) * 100, 2) if results else 0.0
    if metric == "top_labels":
        return [str(item["label"]) for item in results[:count]]
    wanted = str(target).strip().casefold()
    found = next((item for item in results if wanted and (
        wanted == str(item["class_id"]) or
        wanted in [name.strip().casefold() for name in str(item["label"]).split(",")])), None)
    if metric == "matches":
        return found is not None
    return round(float(found["confidence"]) * 100, 2) if found else 0.0
