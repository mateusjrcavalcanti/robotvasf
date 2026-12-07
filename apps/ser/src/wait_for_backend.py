import time
from urllib.error import URLError
from urllib.request import urlopen

deadline = time.monotonic() + 20
while time.monotonic() < deadline:
    try:
        with urlopen("http://127.0.0.1:8000/health", timeout=1) as response:
            if response.status == 200:
                break
    except (URLError, TimeoutError):
        pass
    time.sleep(1)
else:
    raise SystemExit("SER backend did not become ready")
