import unittest
from unittest.mock import MagicMock, patch

from adapters.raspberry_pi.connectivity import LinuxConnectivity


class ConnectivityStatusTests(unittest.TestCase):
    def test_wifi_ip_comes_from_wireless_interface(self):
        sock = MagicMock()
        sock.__enter__.return_value = sock
        with patch("socket.if_nameindex", return_value=[(1, "lo"), (2, "eth0"), (3, "wlan0")]), \
             patch("socket.socket", return_value=sock), \
             patch("fcntl.ioctl", return_value=b"\x00" * 20 + bytes([192, 168, 1, 42])) as ioctl:
            self.assertEqual(LinuxConnectivity.wifi_ip_address(), "192.168.1.42")
            self.assertIn(b"wlan0", ioctl.call_args.args[2])

    def test_disconnected_wifi_has_no_ip(self):
        connectivity = LinuxConnectivity.__new__(LinuxConnectivity)
        connectivity.wifi = MagicMock()
        connectivity.wifi.execute.return_value = {"wifi": "desconectado", "wifi_network": None}
        connectivity._run = MagicMock(return_value="")
        with patch.object(connectivity, "wifi_ip_address") as ip:
            status = connectivity.status()
        self.assertIsNone(status["wifi_network"])
        ip.assert_not_called()


if __name__ == "__main__":
    unittest.main()
