import "blockly/blocks";
import { afterAll, beforeAll, expect, it } from "vitest";
import { serProgram } from "../../src/components/blockly/ser-program";
import { generatePythonFromWorkspaceJson, registerBlockly } from "../../src/components/blockly/workspace";
import { EXAMPLE_PROJECTS, CONVENTIONAL_WORKSPACE_JSON, MODULES_WORKSPACE_JSON } from "../../src/components/blockly/workspace-templates";
import { catalog } from "../../src/components/blockly/block-catalog";
import { clearHubModules, setHubModules } from "../../src/components/blockly/module-options";

beforeAll(() => {
  registerBlockly();
  setHubModules([{ address: 3, kind: "environment", available: true }, { address: 8, kind: "infravermelho", available: true },
    { address: 9, kind: "infravermelho", available: true }, { address: 16, kind: "motor_de_passo", available: true }, { address: 32, kind: "servomotor", available: true }]);
});
afterAll(clearHubModules);
it("keeps conventional vision running with the camera visible until manually stopped", () => {
  const program = serProgram(CONVENTIONAL_WORKSPACE_JSON, "conventional");
  expect(program.events?.some(event => event.event === "timer")).toBe(false);
  expect(JSON.stringify(program)).not.toContain('"operation":"system.stop"');
  expect(JSON.stringify(program)).not.toContain('"operation":"display.hide_camera"');
});
export function selectExampleFiles(source: Record<string, unknown>) {
  const selected = structuredClone(source);
  visit(selected, item => {
    const files: Record<string, string> = { display_show_image: "example.png", display_play_video: "example.mp4", native_speaker_play: "example.wav" };
    const file = files[String(item.type)];
    if (file) (item.fields as Record<string, unknown>).FILE = file;
  });
  return selected;
}
function visit(value: unknown, inspect: (item: Record<string, unknown>) => void) {
  if (!value || typeof value !== "object") return;
  inspect(value as Record<string, unknown>);
  Object.values(value).forEach(item => visit(item, inspect));
}
it("all current activities compile without retired blocks or busy loops", () => {
  expect(EXAMPLE_PROJECTS).toHaveLength(8);
  const retired = new Set(catalog.blocks.filter(b => b.legacy).map(b => b.type));
  const covered = new Set<string>();
  for (const example of EXAMPLE_PROJECTS) {
    visit(example.workspace, item => {
      if (typeof item.type === "string") {
        expect(retired.has(item.type), example.name + ": " + item.type).toBe(false);
        expect(item.type, example.name).not.toBe("control_forever");
        covered.add(item.type);
      }
    });
    const source = selectExampleFiles(example.workspace);
    expect(generatePythonFromWorkspaceJson(source), example.name).toContain("def ");
    const program = serProgram(source, example.visionMode);
    expect(program.operations?.length || program.events?.length, example.name).toBeGreaterThan(0);
    for (const event of program.events ?? []) if (event.event === "periodic") expect(event.interval).toBeGreaterThanOrEqual(.5);
  }
  for (const type of ["event_when_ir_pair_changed", "module_stepper_run", "module_stepper_stop", "event_when_stepper_state", "module_servo_position", "module_temperature", "module_humidity", "module_light", "native_imu_orientation", "native_imu_acceleration", "native_imu_gyroscope", "display_show_image", "native_microphone_record_while", "native_speaker_play", "native_speaker_play_recording"]) expect(covered.has(type), type).toBe(true);
});
it("keeps one independent project per neural mode and uses bundled media", () => {
  for (const mode of ["objects", "classification", "segmentation", "poses"]) expect(EXAMPLE_PROJECTS.filter(e => e.visionMode === mode)).toHaveLength(1);
  expect(EXAMPLE_PROJECTS.filter(e => e.requiresFiles)).toHaveLength(0);
  const program = serProgram(MODULES_WORKSPACE_JSON, "conventional");
  const media: Record<string, unknown>[] = [];
  visit(program, item => {
    if (item.operation === "display.show_image" || item.operation === "audio.play") media.push(item);
  });
  expect(media).toEqual(expect.arrayContaining([
    expect.objectContaining({ operation: "display.show_image", file: "logo.png" }),
    expect.objectContaining({ operation: "audio.play", file: "fase-tigrun-qubodup.wav", loop: true }),
  ]));
});
