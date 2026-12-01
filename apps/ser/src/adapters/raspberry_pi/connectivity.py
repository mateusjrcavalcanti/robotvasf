import subprocess
import os
import shutil
from adapters.raspberry_pi.connman_wifi import ConnmanWifi


class LinuxConnectivity:
    def __init__(self):
        backend = os.environ.get('ROBOTVASF_SER_WIFI_BACKEND', 'auto')
        if backend == 'auto':
            backend = 'connman'
            if shutil.which('nmcli') and subprocess.run(['systemctl', 'is-active', '--quiet', 'NetworkManager'], timeout=3).returncode == 0:
                backend = 'networkmanager'
        if backend == 'networkmanager':
            from adapters.raspberry_pi.networkmanager_wifi import NetworkManagerWifi
            self.wifi = NetworkManagerWifi()
        elif backend == 'connman':
            self.wifi = ConnmanWifi()
        else:
            raise ValueError('Backend Wi-Fi deve ser auto, connman ou networkmanager')

    def _run(self, arguments):
        result = subprocess.run(arguments, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Serviço de conectividade indisponível")
        return result.stdout.strip()

    def status(self):
        wifi = bluetooth = "indisponível"
        wifi_network = None
        bluetooth_connected = []
        try:
            details = self.wifi.execute("details")
            wifi, wifi_network = details["wifi"], details["wifi_network"]
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass
        try:
            peers = self._run(["bluetoothctl", "devices", "Connected"])
            for line in peers.splitlines():
                parts = line.split(' ', 2)
                if len(parts) == 3 and parts[0] == 'Device':
                    bluetooth_connected.append({"id": parts[1], "name": parts[2], "kind": "computer", "ble": True,
                                                "connected": True, "paired": True})
            bluetooth = "conectado" if bluetooth_connected else "desconectado"
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass
        return {"wifi": wifi, "bluetooth": bluetooth, "wifi_network": wifi_network, "bluetooth_connected": bluetooth_connected}

    def scan_wifi(self):
        return self.wifi.execute("scan")

    def bluetooth_devices(self):
        devices = []
        for line in self._run(["bluetoothctl", "devices"]).splitlines():
            parts = line.split(" ", 2)
            if len(parts) < 3 or parts[0] != "Device":
                continue
            info = self._run(["bluetoothctl", "info", parts[1]])
            devices.append({"id": parts[1], "name": parts[2], "kind": "computer",
                            "ble": True, "paired": "Paired: yes" in info,
                            "connected": "Connected: yes" in info})
        return devices

    def connect_wifi(self, password, ssid="RobotVASF"):
        self.wifi.execute("connect", password, ssid)

    def disconnect_wifi(self):
        self.wifi.execute("disconnect")

    def authorize_bluetooth(self, accepted):
        self._run(["bluetoothctl", "pairable", "on" if accepted else "off"])
        self._run(["bluetoothctl", "discoverable", "on" if accepted else "off"])

    def disconnect_bluetooth(self):
        for line in self._run(["bluetoothctl", "devices", "Connected"]).splitlines():
            self._run(["bluetoothctl", "disconnect", line.split()[1]])
