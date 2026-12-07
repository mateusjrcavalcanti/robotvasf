export type SerTransport = "simulation" | "ble";

export function serTransport(
  configured = import.meta.env.VITE_SER_TRANSPORT,
  development = import.meta.env.DEV,
): SerTransport {
  if (!configured) return development ? "simulation" : "ble";
  if (configured === "simulation" || configured === "ble") return configured;
  throw new Error("VITE_SER_TRANSPORT deve ser simulation ou ble.");
}
