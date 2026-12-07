import json
import os
from pathlib import Path
import logging
import secrets
import time


class Pairing:
    def __init__(self):
        self.accepting = True
        self.owner = None
        self.pin = None
        self.deadline = 0
        self.active = None
        self.attempts = 0
        self.locked_until = 0

    def history_path(self):
        assets = os.environ.get("ROBOTVASF_SER_ASSETS")
        return Path(assets).parent / "authorized-peers.json" if assets else None

    def trusted_peers(self):
        path = self.history_path()
        if path is None:
            return set()
        try:
            data = json.loads(path.read_text())
            if data.get("boot_id") == Path("/proc/sys/kernel/random/boot_id").read_text().strip():
                return set(data["peers"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return set()

    def remember(self, owner):
        peer = getattr(owner, "peer", None)
        path = self.history_path()
        if not peer or path is None:
            return
        try:
            peers = self.trusted_peers() | {peer}
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps({
                "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                "peers": sorted(peers),
            }))
            temporary.chmod(0o600)
            temporary.replace(path)
        except OSError:
            logging.getLogger(__name__).exception("Falha ao registrar autorização BLE")

    def request(self, owner):
        if time.monotonic() < self.locked_until:
            raise ValueError("Aguarde antes de solicitar outro PIN")
        if self.active is owner:
            return
        if self.active is not None:
            previous = self.active
            if not getattr(owner, "peer", None) or owner.peer != getattr(previous, "peer", None):
                raise ValueError("SER já está conectado a um cliente")
            previous.disconnect()
            self.clear(previous)
        if getattr(owner, "peer", None) in self.trusted_peers():
            self.active = owner
            self.owner, self.pin, self.deadline = None, None, 0
            return
        if self.owner is owner and time.monotonic() < self.deadline:
            return
        if self.owner is not None and self.owner is not owner and time.monotonic() < self.deadline:
            raise ValueError("Há outra solicitação de conexão aguardando autorização")
        if not self.accepting:
            raise ValueError("Novos acessos ao SPW estão desativados no SER")
        self.owner = owner
        self.pin = f"{secrets.randbelow(10000):04d}"
        self.deadline = time.monotonic() + 120
        self.attempts = 5

    def authorize(self, owner, pin):
        if self.owner is not owner or time.monotonic() >= self.deadline:
            raise ValueError("Autorização expirada")
        if not isinstance(pin, str) or not secrets.compare_digest(pin, self.pin):
            self.attempts -= 1
            if self.attempts <= 0:
                self.locked_until = time.monotonic() + 60
                self.clear(owner)
            raise ValueError("PIN inválido")
        self.active = owner
        self.remember(owner)
        self.owner, self.pin, self.deadline = None, None, 0

    def clear(self, owner):
        if self.owner is owner:
            self.owner, self.pin, self.deadline = None, None, 0
        if self.active is owner:
            self.active = None

    def cancel_pending(self):
        owner = self.owner
        if owner is not None:
            self.clear(owner)
            disconnect = getattr(owner, 'disconnect', None)
            if disconnect is not None:
                disconnect()

    def set_accepting(self, accepted):
        self.accepting = bool(accepted)
        if not self.accepting:
            self.cancel_pending()

    def status(self):
        remaining = max(0, int(self.deadline - time.monotonic()))
        return {"pin": self.pin if remaining else None, "seconds": remaining, "accepting": self.accepting, "pending_peer": getattr(self.owner, "peer", None) if remaining else None}


pairing = Pairing()
