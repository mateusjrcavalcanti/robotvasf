import { expect, it } from "vitest";
import { SerStateStore, EMPTY_SER_STATE } from "../../src/lib/ser-state";
import type { Reply } from "../../src/lib/ser-client";
const snapshot: Reply = { type: "device.info", settings: { name: "SER", hostname: "ser", volume: 25 },
  metrics: { cpu: 10, memory: 30, temperature: 40, uptime_seconds: 60 }, modules: [{ address: 3, name: "Ambiental", capabilities: ["ambiental"] }],
  readings: [{ address: 3, values: { temperature_c: 24 } }], timestamp: 100 };
it("keeps initial information and readings ready before a dialog subscribes", () => {
  const state = new SerStateStore();
  state.accept(snapshot);
  expect(state.getSnapshot().info?.settings.hostname).toBe("ser");
  expect(state.getSnapshot().readings[0].values?.temperature_c).toBe(24);
  const unsubscribe = state.subscribe(() => {}); unsubscribe();
  expect(state.getSnapshot().info?.settings.volume).toBe(25);
});
it("merges updates, removes readings for disconnected modules, and clears recovered native errors", () => {
  const state = new SerStateStore(); state.accept(snapshot);
  state.accept({ type: "device.changed", info: { metrics: { cpu: 20, memory: 35, temperature: 41, uptime_seconds: 65 } } });
  expect(state.getSnapshot().info?.settings.volume).toBe(25);
  expect(state.getSnapshot().info?.metrics.cpu).toBe(20);
  state.accept({ type: "orientation.changed", orientation: null, orientation_error: "IMU ausente" });
  expect(state.getSnapshot().info?.native_devices?.imu.available).toBe(false);
  state.accept({ type: "orientation.changed", orientation: { roll_deg: 1, pitch_deg: 2, acceleration_m_s2: [0, 0, 9], gyroscope_deg_s: [0, 0, 0] } });
  expect(state.getSnapshot().info?.orientation_error).toBeNull();
  expect(state.getSnapshot().info?.native_devices?.imu.available).toBe(true);
  state.accept({ type: "modules", modules: [] });
  expect(state.getSnapshot().readings).toEqual([]);
  expect(state.getSnapshot().info?.modules).toEqual([]);
  state.clear(); expect(state.getSnapshot()).toBe(EMPTY_SER_STATE);
});

it("merges partial readings without losing unchanged modules or retaining old errors", () => {
  const state = new SerStateStore(); state.accept(snapshot);
  state.accept({ type: "modules", modules: [...snapshot.modules!, { address: 8, name: "IR", capabilities: ["infravermelho"] }] });
  state.accept({ type: "sensor.readings", partial: true, readings: [{ address: 8, error: "Falha de leitura" }], timestamp: 101 });
  expect(state.getSnapshot().readings).toHaveLength(2);
  state.accept({ type: "sensor.readings", partial: true, readings: [{ address: 8, values: { infrared: [true] } }], timestamp: 102 });
  expect(state.getSnapshot().readings.find(reading => reading.address === 8)?.error).toBeUndefined();
  expect(state.getSnapshot().readings.find(reading => reading.address === 3)?.values?.temperature_c).toBe(24);
});
