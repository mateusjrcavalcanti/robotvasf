export type SerModule = {
  address: number;
  name: string;
  capabilities: string[];
};

export type ModuleReadings = {
  temperature_c: number;
  humidity_percent: number;
  light_percent: number;
  infrared: boolean[];
};

export type SerStatus = {
  metrics?: { cpu: number | null; memory: number | null; temperature: number | null; uptime_seconds: number | null };
  wifi_network?: import("./kiosk/types").WifiNetwork | null;
  bluetooth_connected?: import("./kiosk/types").BluetoothDevice[];
  display?: DisplayState;
  hardware_error?: string | null;
  pairing?: { pin: string | null; seconds: number };
  mode: "simulation" | "raspberry-pi";
  wifi: string;
  bluetooth: string;
  modules: SerModule[];
  execution: { id: number | null; status: "idle" | "running" | "completed" | "failed" | "cancelled"; error?: string | null };
  text: string | null;
};

export type DisplayState = {
  text: string | null;
  media: { kind: "image" | "video"; name: string; sha256: string; loop: boolean; revision: number } | null;
  position: "center" | "top_left" | "top_center" | "top_right" | "middle_left" | "middle_right" | "bottom_left" | "bottom_center" | "bottom_right" | "custom";
  x: number; y: number; width: number; height: number;
};

export type ConnectivityAction =
  | { action: "wifi.connect"; password: string; ssid?: string }
  | { action: "wifi.disconnect" | "bluetooth.accept" | "bluetooth.reject" | "bluetooth.disconnect" };

export async function readSer<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { cache: "no-store", signal });
  if (!response.ok) throw new Error("Não foi possível consultar o SER.");
  return response.json() as Promise<T>;
}

export async function changeSerConnectivity(action: ConnectivityAction): Promise<void> {
  const response = await fetch("/api/connectivity", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(action),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "Falha na operação.");
  }
}
