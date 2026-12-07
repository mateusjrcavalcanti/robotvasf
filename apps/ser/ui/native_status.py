"""Read-only health snapshot shared with SPW; never capture or play audio."""
def probe_native_status(request):
    try:
        status = request("/native/status")
        return status if isinstance(status, dict) else {}
    except (OSError, ValueError):
        return {}
