import { describe, expect, it, vi } from "vitest";
import { serTransport } from "../../src/lib/ser-transport";
import { SerClient } from "../../src/lib/ser-client";

describe("conexão padronizada do SER", () => {
  it("usa simulação no desenvolvimento e BLE em produção", () => {
    expect(serTransport("", true)).toBe("simulation");
    expect(serTransport("", false)).toBe("ble");
  });

  it("permite testar BLE no desenvolvimento e simulação no build", () => {
    expect(serTransport("ble", true)).toBe("ble");
    expect(serTransport("simulation", false)).toBe("simulation");
    expect(() => serTransport("invalid", false)).toThrow("VITE_SER_TRANSPORT");
  });

  it("encaminha Conectar ao adaptador BLE quando configurado", async () => {
    const client = new SerClient();
    const connect = vi.spyOn(client, "connectBluetooth").mockResolvedValue({ type: "authorized" });
    await expect(client.connect("ble")).resolves.toEqual({ type: "authorized" });
    expect(connect).toHaveBeenCalledOnce();
  });
});


it.each(["conexão GATT", "descoberta do serviço SER"])("identifica falha na etapa %s", async stage => {
  const failure = new Error("Connection attempt failed.");
  const device = Object.assign(new EventTarget(), {
    name: "RobotVASF SER",
    gatt: {
      connected: false,
      connect: stage === "conexão GATT" ? vi.fn().mockRejectedValue(failure) : vi.fn().mockResolvedValue({
        getPrimaryService: vi.fn().mockRejectedValue(failure),
      }),
      disconnect: vi.fn(),
    },
  });
  const requestDevice = vi.fn().mockResolvedValue(device);
  vi.stubGlobal("navigator", { bluetooth: { requestDevice } });
  try {
    const client = new SerClient();
    await expect(client.connectBluetooth()).rejects.toThrow(`Falha BLE em ${stage} (RobotVASF SER): Connection attempt failed.`);
    expect(device.gatt.disconnect).toHaveBeenCalledOnce();
    expect(requestDevice).toHaveBeenCalledWith({
      filters: [{ namePrefix: "RobotVASF" }],
      optionalServices: ["9bb70001-6e5f-4d42-9235-764173460001"],
    });
  } finally { vi.unstubAllGlobals(); }
});
