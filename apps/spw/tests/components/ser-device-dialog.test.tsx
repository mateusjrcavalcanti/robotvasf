// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { SerClient } from "../../src/lib/ser-client";
import { SerDeviceDialog } from "../../src/components/ser-device-dialog";
it("opens with cached information and receives events without polling from the modal", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const client = new SerClient();
  const command = vi.spyOn(client, "command");
  client.state.accept({ type: "device.info", settings: { name: "Meu SER", hostname: "meuser", volume: 25 },
    metrics: { cpu: 10, memory: 30, temperature: 40, uptime_seconds: 60 }, modules: [], network: { wifi: "conectado" }, ip: "192.168.1.2" });
  const container = document.createElement("div"); document.body.append(container); const root = createRoot(container);
  try {
    await act(async () => root.render(<SerDeviceDialog client={client} mode="info" onClose={() => {}} />));
    expect(document.body.textContent).toContain("Meu SER");
    expect(document.body.textContent).toContain("192.168.1.2");
    expect(document.body.textContent).not.toContain("Consultando o dispositivo");
    await act(async () => client.state.accept({ type: "device.changed", info: { ip: "192.168.1.3" } }));
    expect(document.body.textContent).toContain("192.168.1.3");
    await act(async () => client.state.accept({ type: "orientation.changed", orientation: null, orientation_error: "IMU removida" }));
    expect(document.body.textContent).toContain("IMU removida");
    expect(command).not.toHaveBeenCalled();
  } finally { await act(async () => root.unmount()); container.remove(); }
});
