import { useEffect, useState } from "react";
import type { WifiNetwork, BluetoothDevice } from "../lib/kiosk/types";
import { changeSerConnectivity, type ConnectivityAction } from "../lib/ser-api";
import { WifiScreen } from "./kiosk/wifi-screen";
import { BluetoothScreen } from "./kiosk/bluetooth-screen";
import { FeedbackDialog } from "./kiosk/feedback-dialog";

type Props = { radio: "wifi" | "bluetooth"; status: string; simulated: boolean; onBack: () => void };

export function ConnectivityPanel({ radio, status, simulated, onBack }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [networks, setNetworks] = useState<WifiNetwork[]>([]);
  const [bluetooth, setBluetooth] = useState<{ devices: BluetoothDevice[]; adapter_on: boolean; ble_active: boolean }>({ devices: [], adapter_on: false, ble_active: false });
  async function refresh() {
    setBusy(true);
    try {
      const response = await fetch(`/api/connectivity/${radio}`);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "Wi-Fi indisponível");
      if (radio === "wifi") setNetworks(payload.networks);
      else setBluetooth(payload);
      setError(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha na busca de redes");
    } finally { setBusy(false); }
  }
  useEffect(() => { void refresh(); }, [radio, status]);

  async function change(action: ConnectivityAction) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await changeSerConnectivity(action);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha ao comunicar com o SER");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ser-original-screen">
      {radio === "wifi" ? (
        <WifiScreen
          networks={networks}
          scanning={busy} connectingId={busy ? "robotvasf" : null}
          onBack={onBack} onRefresh={() => void refresh()}
          onConnect={(id, password) => void change({ action: "wifi.connect", ssid: networks.find(network => network.id === id)?.ssid, password: password ?? "" })}
          onForget={() => void change({ action: "wifi.disconnect" })}
        />
      ) : (
        <BluetoothScreen
          devices={bluetooth.devices}
          adapterOn={bluetooth.adapter_on} bleActive={bluetooth.ble_active} agentActive={discovering} discovering={discovering}
          onBack={onBack}
          onStartPairing={() => { setDiscovering(true); if (!simulated) void change({ action: "bluetooth.accept" }); }}
          onStopPairing={() => { setDiscovering(false); if (!simulated) void change({ action: "bluetooth.reject" }); }}
          onConnect={() => void change({ action: "bluetooth.accept" })}
          onDisconnect={() => void change({ action: "bluetooth.disconnect" })}
        />
      )}
      <FeedbackDialog message={error} onClose={() => setError(null)} />
    </div>
  );
}
