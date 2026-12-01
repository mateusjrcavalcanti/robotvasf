import { StatusBar as KioskStatusBar } from "./kiosk/status-bar";
import type { SerStatus } from "../lib/ser-api";

type Props = Pick<SerStatus, "mode" | "wifi" | "bluetooth" | "metrics" | "wifi_network" | "bluetooth_connected"> & {
  online: boolean;
  navigate: (screen: "wifi" | "bluetooth" | "diagnostics") => void;
};

export function StatusBar({ online, mode, bluetooth, metrics, wifi_network, bluetooth_connected, navigate }: Props) {
  return (
    <KioskStatusBar
      system={{
        hostname: mode === "simulation" ? "SER · Simulação" : "RobotVASF SER",
        online, backend: online ? "connected" : "disconnected",
        cpu: metrics?.cpu ?? NaN, memory: metrics?.memory ?? NaN, temperature: metrics?.temperature ?? NaN, battery: null,
        uptime: metrics?.uptime_seconds == null ? "—" : Math.floor(metrics.uptime_seconds / 60) + " min", firmware: "SER", buildDate: "—",
      }}
      wifi={wifi_network ?? undefined}
      bluetoothConnected={bluetooth_connected ?? []}
      bluetoothStatus={{ enabled: bluetooth !== "indisponível", discoverable: false }}
      onNavigate={(screen) => {
        if (screen === "wifi" || screen === "bluetooth" || screen === "diagnostics") navigate(screen);
      }}
    />
  );
}
