from threading import Lock


class SimulatedConnectivity:
    """Local fixture for the SER management screens."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._wifi = "desconectado"
        self._bluetooth = "desconectado"

    def status(self) -> dict[str, str]:
        from transports.pairing import pairing
        with self._lock:
            connected = pairing.active is not None
            return {"wifi": self._wifi, "bluetooth": "conectado" if connected else "desconectado",
                    "wifi_network": self.scan_wifi()[0] if self._wifi == "conectado" else None,
                    "bluetooth_connected": [{"id": "spw-simulado", "name": "SPW simulado", "kind": "computer",
                        "ble": True, "paired": True, "connected": True}] if connected else []}

    def scan_wifi(self):
        return [{"id": "robotvasf", "ssid": "RobotVASF", "signal": 80, "secured": True,
                 "connected": self._wifi == "conectado", "saved": False}]

    def bluetooth_devices(self):
        from transports.pairing import pairing
        connected = pairing.active is not None
        return [{"id": "spw-simulado", "name": "SPW simulado", "kind": "computer",
                 "ble": True, "paired": connected, "connected": connected}]

    def connect_wifi(self, password: str, ssid="RobotVASF") -> None:
        if ssid != "RobotVASF":
            raise ValueError("Rede simulada indisponível")
        if password != "robotvasf":
            raise ValueError("Senha inválida para a rede simulada")
        with self._lock:
            self._wifi = "conectado"

    def disconnect_wifi(self) -> None:
        with self._lock:
            self._wifi = "desconectado"

    def bluetooth_state(self):
        from transports.pairing import pairing
        return {"powered": True, "pairable": pairing.accepting, "discoverable": pairing.accepting}

    def authorize_bluetooth(self, accepted: bool) -> None:
        from transports.pairing import pairing
        pairing.set_accepting(accepted)
        with self._lock:
            self._bluetooth = "conectado" if accepted else "recusado"

    def disconnect_bluetooth(self, identifier=None) -> None:
        from transports.pairing import pairing
        if identifier not in (None, "spw-simulado"):
            raise ValueError("Dispositivo não está conectado")
        if pairing.active is not None:
            pairing.active.disconnect()
        with self._lock:
            self._bluetooth = "desconectado"
