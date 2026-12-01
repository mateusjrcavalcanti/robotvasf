from adapters.contracts import ModuleAdapter, ModuleUnavailable

_modules: ModuleAdapter | None = None
_display = None
_native = None


def configure(modules: ModuleAdapter | None, display, native=None):
    global _modules, _display, _native
    _modules, _display, _native = modules, display, native


def configured():
    return _display is not None


def native():
    if _native is None:
        raise RuntimeError("Funcionalidades nativas do SER não configuradas")
    return _native


def modules() -> ModuleAdapter:
    if _modules is None:
        raise ModuleUnavailable("Adaptador de módulos indisponível")
    return _modules


def display():
    if _display is None:
        raise RuntimeError("Display SER não configurado")
    return _display
