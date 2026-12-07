import type { Reply, SerInfo, SerModule, SerReading, SerData } from "./ser-client";
import type { SerVisionCapabilities } from "./vision";

export type SerState = {
  info: SerInfo | null; modules: SerModule[]; readings: SerReading[]; readingTime: number;
  vision: SerVisionCapabilities | null; updatedAt: number; data: Record<string, SerData>;
};
export const EMPTY_SER_STATE: SerState = { info: null, modules: [], readings: [], readingTime: 0, vision: null, updatedAt: 0, data: {} };
/** One immutable snapshot for every consumer; opening a dialog never starts polling. */
export class SerStateStore {
  private current: SerState = EMPTY_SER_STATE;
  private listeners = new Set<() => void>();
  getSnapshot = () => this.current;
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  clear() { this.current = EMPTY_SER_STATE; this.listeners.forEach(listener => listener()); }
  accept(reply: Reply) {
    let info = this.current.info, modules = this.current.modules, readings = this.current.readings;
    let readingTime = this.current.readingTime, vision = this.current.vision, data = this.current.data;
    let relevant = false;
    if (reply.type === "device.info" && reply.settings && reply.metrics) { info = reply as SerInfo & Reply; relevant = true; }
    if (reply.type === "device.changed" && reply.info && info) { info = { ...info, ...reply.info }; relevant = true; }
    if (reply.modules) { modules = reply.modules.slice(0, 32); relevant = true; }
    if (reply.vision) { vision = reply.vision; relevant = true; }
    if (reply.info?.vision) vision = reply.info.vision;
    if (reply.type === "sensor.readings" || (reply.type === "device.info" && reply.readings)) {
      const incoming = (reply.readings ?? []).slice(0, 32);
      readings = reply.partial ? [...new Map([...readings, ...incoming].map(reading => [reading.address, reading])).values()].slice(0, 32) : incoming;
      readingTime = reply.timestamp ?? Date.now() / 1000;
      relevant = true;
    }
    if (reply.type === "orientation.changed" && info) {
      info = { ...info, orientation: reply.orientation ?? null, orientation_error: reply.orientation_error ?? null,
        native_devices: { ...info.native_devices, imu: { available: !!reply.orientation, detail: reply.orientation_error ?? null } } };
      relevant = true;
    }
    if (reply.type === "device.settings" && reply.settings && info) { info = { ...info, settings: reply.settings }; relevant = true; }
    if (reply.type === "execution.data") {
      const item = reply as unknown as SerData;
      data = { ...data, [item.channel]: item };
      const keys = Object.keys(data); for (const key of keys.slice(0, Math.max(0, keys.length - 32))) delete data[key];
      relevant = true;
    }
    if (!relevant) return;
    const available = new Set(modules.map(module => module.address));
    readings = readings.filter(reading => available.has(reading.address));
    if (info) info = { ...info, modules, ...(vision ? { vision, native_devices: { ...info.native_devices, camera: { ...info.native_devices?.camera, available: vision.available, detail: vision.error ?? info.native_devices?.camera?.detail ?? null } } } : {}) };
    this.current = { info, modules, readings, readingTime, vision, data, updatedAt: Date.now() };
    this.listeners.forEach(listener => listener());
  }
}
