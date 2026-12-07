# Buildroot 2025.02.12 upgrades Starlette to 0.50.0, but its FastAPI 0.116.1
# metadata requires Starlette <0.48. Pin the compatible upstream release.
# This file is read before upstream .mk files; GNU make override preserves pins.
override PYTHON_FASTAPI_VERSION := 0.121.3
override PYTHON_FASTAPI_SITE := https://files.pythonhosted.org/packages/80/f0/086c442c6516195786131b8ca70488c6ef11d2f2e33c9a893576b2b0d3f7
