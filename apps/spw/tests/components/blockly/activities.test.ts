import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import { beforeAll, expect, it } from "vitest";
import { registerBlockly, generatePythonFromWorkspaceJson } from "../../../src/components/blockly/workspace";
import { AUDIO_WORKSPACE_JSON, MODULES_WORKSPACE_JSON, EXAMPLE_PROJECTS } from "../../../src/components/blockly/workspace-templates";
import { serProgram } from "../../../src/components/blockly/ser-program";
import { setHubModules } from "../../../src/components/blockly/module-options";

beforeAll(() => {
  registerBlockly();
  setHubModules([{ address: 3, kind: "environment", available: true }, { address: 8, kind: "infravermelho", available: true }, { address: 9, kind: "infravermelho", available: true },
    { address: 16, kind: "motor_de_passo", available: true }, { address: 32, kind: "servomotor", available: true }]);
});
it("runs all eight activities through the Python executor with simulated devices", () => {
  const activities = EXAMPLE_PROJECTS.map(example => {
    const workspace = structuredClone(example.workspace);
    function visit(value: unknown) {
      if (!value || typeof value !== "object") return;
      const item = value as Record<string, unknown>;
      const files: Record<string, string> = { display_show_image: "example.png", display_play_video: "example.mp4", native_speaker_play: "example.wav" };
      if (files[String(item.type)]) (item.fields as Record<string, unknown>).FILE = files[String(item.type)];
      Object.values(item).forEach(visit);
    }
    visit(workspace);
    return { name: example.name, kind: example.workspace === MODULES_WORKSPACE_JSON ? "modules" : example.workspace === AUDIO_WORKSPACE_JSON ? "recorder" :
      ["objects", "classification", "segmentation", "poses"].includes(example.visionMode) || example.id.endsWith("000006") ? "vision" : "finite",
      program: serProgram(workspace, example.visionMode) };
  });
  const result = spawnSync(resolve("../ser/.venv/bin/python"), [resolve("tests/fixtures/run_activities.py")], {
    input: JSON.stringify(activities), encoding: "utf8", timeout: 55000,
    env: { ...process.env, PYTHONPATH: resolve("../ser/src"), ROBOTVASF_SER_MODE: "simulation" },
  });
  expect(result.error, result.stderr).toBeUndefined();
  expect(result.status, result.stderr + result.stdout).toBe(0);
  expect(JSON.parse(result.stdout)).toHaveLength(8);
}, 60000);

it("uses sensor change events, captured readings and a parameterized direction procedure", () => {
  const program = serProgram(MODULES_WORKSPACE_JSON, "conventional");
  const events = program.events ?? [];
  expect(events.some(event => event.event === "periodic")).toBe(false);
  const numeric = events.filter(event => event.event === "change" && (event.tolerance ?? 0) > 0);
  expect(numeric).toHaveLength(6);
  expect(numeric.every(event => event.initial)).toBe(true);
  // Blockly traverses roots by position; moving blocks must not affect this check.
  expect(numeric.map(event => [event.interval, event.tolerance])).toEqual(expect.arrayContaining([
    [1, .5], [1, 1], [.5, 2], [.1, 2], [.1, .2], [.1, 2],
  ]));
  expect(program.procedures).toHaveLength(2);
  expect(program.procedures?.[0]).toMatchObject({ name: "Aplicar direção", parameters: ["novo_lado", "novo_sentido", "novo_angulo"] });
  for (const event of numeric) expect(JSON.stringify(event.body)).toContain('"sample_source":"event"');
});

it("exports the event-driven example with its procedure as valid Python", () => {
  const code = generatePythonFromWorkspaceJson(MODULES_WORKSPACE_JSON);
  expect(code).toContain("system.execute_program");
  const result = spawnSync(resolve("../ser/.venv/bin/python"), ["-c", "import ast, sys; ast.parse(sys.stdin.read())"], {
    input: code, encoding: "utf8", timeout: 5000,
  });
  expect(result.status, result.stderr).toBe(0);
});

it("commands continuous motion only on presence changes and displays motor events", () => {
  const program=serProgram(MODULES_WORKSPACE_JSON,"conventional");
  const document=JSON.stringify(program);
  expect(document).not.toContain('"stepper.move"');
  expect(document).not.toContain('"control.forever"');
  expect(document).not.toContain('passos_motor');
  const actions:Record<string,unknown>[]=[];
  function visit(value:unknown) {
    if (!value || typeof value!=="object") return;
    if ("operation" in value) actions.push(value as Record<string,unknown>);
    Object.values(value).forEach(visit);
  }
  visit(program.procedures);
  expect(actions?.filter(action=>action.operation==="stepper.run")).toMatchObject([
    {mode:"continuous",direction:-1,speed:250,acceleration:500},
    {mode:"continuous",direction:1,speed:250,acceleration:500},
  ]);
  const motorEvents=program.events?.filter(event=>event.condition && typeof event.condition==="object" && 'resource' in event.condition && event.condition.resource==="stepper");
  expect(motorEvents?.map(event=>event.condition && typeof event.condition==="object" && 'state' in event.condition ? event.condition.state : null)).toEqual(["changed"]);
});

it("records and replays temporary audio from separate infrared events", () => {
  const program = serProgram(AUDIO_WORKSPACE_JSON, "conventional");
  const sensors = program.events?.filter(event => event.event === "detect");
  expect(sensors).toHaveLength(2);
  expect(sensors?.every(event => event.transition === "rising")).toBe(true);
  const recordingEvent = sensors?.find(event => event.block_id === "recorder_38");
  const playbackEvent = sensors?.find(event => event.block_id === "recorder_42");
  expect(JSON.stringify(recordingEvent)).toContain('"operation":"audio.capture_while"');
  expect(JSON.stringify(recordingEvent)).toContain('"sensor":"infrared"');
  expect(JSON.stringify(recordingEvent)).not.toContain('"sample_source":"event"');
  expect(JSON.stringify(playbackEvent)).toContain('"operation":"audio.play_recording"');
  expect(JSON.stringify(program)).not.toContain('"operation":"audio.tone"');
  expect(program.module_resources).toMatchObject([
    {name:"IR esquerdo",kind:"infravermelho"}, {name:"IR direito",kind:"infravermelho"},
  ]);
});
