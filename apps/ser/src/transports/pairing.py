import secrets
import time


class Pairing:
    def __init__(self):
        self.owner = None
        self.pin = None
        self.deadline = 0
        self.active = None
        self.attempts = 0
        self.locked_until = 0

    def request(self, owner):
        if time.monotonic() < self.locked_until:
            raise ValueError("Aguarde antes de solicitar outro PIN")
        if self.active is not None:
            raise ValueError("SER já está conectado a um cliente")
        if self.owner is owner and time.monotonic() < self.deadline:
            return
        if self.owner is not None and self.owner is not owner and time.monotonic() < self.deadline:
            raise ValueError("Há outra solicitação de conexão aguardando autorização")
        self.owner = owner
        self.pin = f"{secrets.randbelow(1000000):06d}"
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
        self.owner, self.pin, self.deadline = None, None, 0

    def clear(self, owner):
        if self.owner is owner:
            self.owner, self.pin, self.deadline = None, None, 0
        if self.active is owner:
            self.active = None

    def status(self):
        remaining = max(0, int(self.deadline - time.monotonic()))
        return {"pin": self.pin if remaining else None, "seconds": remaining}


pairing = Pairing()
