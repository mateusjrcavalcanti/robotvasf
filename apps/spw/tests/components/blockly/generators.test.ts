import { spawnSync } from "node:child_process";
import * as Blockly from "blockly/core";
import * as En from "blockly/msg/en";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import "blockly/blocks";

import { registerBlocks } from "../../../src/components/blockly/blocks";
import { pythonGenerator, registerPythonGenerators } from "../../../src/components/blockly/generators";
import { serProgram } from "../../../src/components/blockly/ser-program";
import { CAMERA_WORKSPACE_JSON, HELLO_WORLD_WORKSPACE_JSON } from "../../../src/components/blockly/workspace-templates";
import { generatePythonFromWorkspaceJson } from "../../../src/components/blockly/workspace";
import { clearHubModules, setHubModules } from "../../../src/components/blockly/module-options";
import { setSerAssets } from "../../../src/components/blockly/asset-options";
import { toolbox } from "../../../src/components/blockly/toolbox";

let workspace: Blockly.Workspace;

beforeAll(() => {
  const locale = En as unknown as Record<string, unknown>;
  Blockly.setLocale((locale.default ?? locale) as Record<string, string>);
  registerBlocks();
  registerPythonGenerators();
});

it("exports the Hello World blocks as the structured SER program", () => {
  workspace = new Blockly.Workspace();
  expect(serProgram(HELLO_WORLD_WORKSPACE_JSON)).toMatchObject({
    version: 1,
    operations: [
      { operation: "display.show_text", text: "Olá! Este é o SER." },
      { operation: "system.wait", seconds: 5 },
      { operation: "display.clear" },
    ],
  });
});

it("exports the object activity with periodic metrics and a presence event", () => {
  workspace = new Blockly.Workspace();
  const program = serProgram(CAMERA_WORKSPACE_JSON, "objects");
  expect(program.vision).toEqual({ mode: "objects" });
  expect(program.events).toMatchObject([
    { event: "start", body: [{ operation: "display.show_camera", overlay: true, min_confidence: 50 }] },
    { event: "condition", transition: "change", condition: { operation: "camera.sees", label: "person" } },
    { event: "periodic", interval: .5 },
  ]);
  expect(generatePythonFromWorkspaceJson(CAMERA_WORKSPACE_JSON)).toContain("system.execute_program");
});

beforeEach(() => {
  setHubModules([
    { address: 3, kind: "environment", label: "Ambiente 3", available: true },
    { address: 16, kind: "motor_de_passo", label: "Motor 16", available: true },
  ]);
});

afterEach(() => {
  clearHubModules();
  setSerAssets([]);
  workspace.dispose();
});

function createBlock(type: string) {
  return workspace.newBlock(type);
}

function connectNumber(block: Blockly.Block, inputName: string, value: number) {
  const input = block.getInput(inputName);
  const numberBlock = createBlock("math_number");
  numberBlock.setFieldValue(String(value), "NUM");
  input?.connection?.connect(numberBlock.outputConnection!);
}

function generate(blocks: () => void) {
  workspace = new Blockly.Workspace();
  blocks();
  return pythonGenerator.workspaceToCode(workspace);
}

it.each([
  ["steps", -32, "stepper.move", "learning.stepper_move, 16, -32, \"steps\""],
  ["degrees", -90, "stepper.turn", "learning.stepper_move, 16, -90, \"degrees\""],
] as const)("move o motor em %s com valor assinado", (unit, amount, operation, pythonCall) => {
  const code = generate(() => {
    const start = createBlock("event_when_program_starts");
    const move = createBlock("module_stepper_move");
    move.setFieldValue("16", "ADDRESS");
    move.setFieldValue(unit, "UNIT");
    connectNumber(move, "VALUE", amount);
    start.nextConnection?.connect(move.previousConnection!);
  });
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.operations?.[0]).toMatchObject({ operation, address: 16, value: amount });
  expect(code).toContain(pythonCall);
});

it("envia a posição escolhida no bloco de texto", () => {
  const code = generate(() => {
    const start = createBlock("event_when_program_starts");
    const show = createBlock("display_show_text");
    const text = createBlock("text");
    text.setFieldValue("Primeiro", "TEXT");
    show.setFieldValue("top_right", "POS");
    show.getInput("TEXT")?.connection?.connect(text.outputConnection!);
    start.nextConnection?.connect(show.previousConnection!);
  });
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.operations?.[0]).toMatchObject({
    operation: "display.show_text", text: "Primeiro", position: "top_right",
  });
  expect(code).toContain('position="top_right"');
});

function toolboxBlockTypes() {
  return toolbox.contents.flatMap((category) => {
    if (!("contents" in category) || !Array.isArray(category.contents)) return [];
    return category.contents.flatMap((item) => ("type" in item ? [item.type] : []));
  });
}

const nativeBlocklyBlocks = new Set([
  "controls_flow_statements",
  "controls_forEach",
  "lists_create_with",
  "lists_length",
  "logic_boolean",
  "logic_compare",
  "logic_negate",
  "logic_operation",
  "logic_ternary",
  "math_arithmetic",
  "math_constrain",
  "math_modulo",
  "math_number",
  "math_random_int",
  "math_round",
  "math_single",
  "text",
  "text_join",
]);

const customVisibleBlocks = [
  "event_when_ir_detected",
  "event_when_loud_sound",
  "event_when_light",
  "event_when_temperature",
  "event_when_humidity",
  "event_when_tilted",
  "event_when_turning",
  "event_when_vision_object",
  "event_when_track_region",
  "event_when_color",
  "event_when_motion",
  "vision_object_sees",
  "vision_object_count",
  "vision_object_confidence",
  "vision_object_list",
  "vision_code_text",
  "vision_track_metric",
  "vision_track_region",
  "vision_color_region",
  "vision_line_region",
  "vision_shape_metric",
  "vision_motion_intensity",
  "learning_play_note",
  "learning_stop_sound",
  "learning_tilt",
  "learning_turning",
  "learning_mark_heading",
  "learning_turned",
  "learning_light",
  "learning_temperature",
  "learning_humidity",
  "learning_sound",
  "native_imu_orientation",
  "native_imu_acceleration",
  "native_imu_gyroscope",
  "native_microphone_peak",
  "native_microphone_capture",
  "native_microphone_record_while",
  "native_speaker_play",
  "native_speaker_play_recording",
  "module_light",
  "module_infrared",
  "module_stepper_move",
  "module_stepper_run",
  "module_stepper_read",
  "module_stepper_stop",
  "module_servo_position",
  "module_temperature",
  "module_humidity",
  "display_show_text",
  "display_show_camera",
  "display_show_image",
  "display_play_video",
  "display_clear",
  "display_set_position_preset",
  "display_set_size",
  "control_wait",
  "control_stop",
  "event_when_program_starts",
  "event_when_timer_greater_than",
  "control_repeat",
  "control_forever",
  "control_if",
  "control_if_else",
  "control_wait_until",
  "operator_is_between",
  "ser_data_read",
  "ser_data_publish",
  "list_get_item",
  "list_contains",
  "event_every_interval",
  "event_when_ir_pair_changed",
  "event_when_imu_orientation_changed",
  "event_when_imu_acceleration_changed",
  "event_when_imu_gyroscope_changed",
  "event_when_stepper_state",
  "event_when_servo_state",
  "event_when_environment_state",
  "event_when_microphone_state",
  "event_when_speaker_state",
  "event_when_camera_state",
  "event_when_image_state",
  "event_when_video_state",
  "event_when_imu_state",
  "event_when_ser_data_received",
  "event_when_tracking_changed",
  "event_when_line",
  "event_when_shape",
  "event_when_code_read"
] as const;

function prepareStandaloneBlock(type: string) {
  const block = createBlock(type);

  for (const input of block.inputList) {
    if (input.connection?.type === Blockly.ConnectionType.INPUT_VALUE) {
      const checks = input.connection.getCheck();
      if (checks?.includes("Boolean") && !checks.includes("String")) {
        input.connection.connect(createBlock("logic_boolean").outputConnection!);
      } else if (checks?.includes("Array") && !checks.includes("String")) {
        input.connection.connect(createBlock("lists_create_with").outputConnection!);
      } else {
        connectNumber(block, input.name, 1);
      }
    }
  }

  if (type === "control_if" || type === "control_if_else" || type === "control_wait_until") {
    const conditionConnection = block.getInput("COND")?.connection;
    conditionConnection?.targetConnection?.disconnect();
    conditionConnection?.connect(createBlock("logic_boolean").outputConnection!);
  }

  if (!type.startsWith("event_") && block.previousConnection) {
    const startEvent = createBlock("event_when_program_starts");
    startEvent.nextConnection?.connect(block.previousConnection);
  }

  return block;
}

describe("Blockly Python generators (Event-Driven)", () => {
  const publicRuntimeCalls = new Map<string, string>([
    ["control_wait", "system.wait("],
    ["control_stop", "system.stop()"],
    ["module_temperature", "system.invoke(environment.get_temperature, 3)"],
    ["module_humidity", "system.invoke(environment.get_humidity, 3)"],
  ]);

  it("has a generator for every custom visible block", () => {
    workspace = new Blockly.Workspace();

    for (const type of toolboxBlockTypes()) {
      if (nativeBlocklyBlocks.has(type)) continue;
      expect(pythonGenerator.forBlock[type], type).toBeTypeOf("function");
    }
  });

  it("keeps the custom block coverage list aligned with the toolbox", () => {
    workspace = new Blockly.Workspace();
    const customToolboxBlocks = toolboxBlockTypes()
      .filter((type) => !nativeBlocklyBlocks.has(type))
      .sort();

    expect([...customVisibleBlocks].sort()).toEqual(customToolboxBlocks);
  });

  it.each(customVisibleBlocks)("generates valid Python for %s", (type) => {
    workspace = new Blockly.Workspace();
    const block = prepareStandaloneBlock(type);
    const codeResult = pythonGenerator.blockToCode(block);
    const code = Array.isArray(codeResult) ? codeResult[0] : codeResult;

    expect(code.trim(), type).not.toBe("");
    const parsed = spawnSync("python3", ["-c", "import ast, sys; ast.parse(sys.stdin.read())"], {
      input: code,
      encoding: "utf8",
    });
    expect(parsed.error, "Python 3 must be available to validate generated syntax").toBeUndefined();
    expect(parsed.status, parsed.stderr).toBe(0);
  });

  it.each([...publicRuntimeCalls])("maps %s to its public runtime function", (type, call) => {
    workspace = new Blockly.Workspace();
    const block = prepareStandaloneBlock(type);
    const codeResult = pythonGenerator.blockToCode(block);
    const code = Array.isArray(codeResult) ? codeResult[0] : codeResult;

    expect(code, type).toContain(call);
  });

  it("ignores orphan action blocks that are not connected to any event", () => {
    const code = generate(() => {
      createBlock("control_stop");
    });

    expect(code).toContain("Nenhum evento configurado");
    expect(code).not.toContain("system.stop(");
  });

  it("generates code for multiple start events running in parallel", () => {
    const code = generate(() => {
      const start1 = createBlock("event_when_program_starts");
      const stop = createBlock("control_stop");
      start1.nextConnection?.connect(stop.previousConnection!);

      const start2 = createBlock("event_when_program_starts");
      const clearDisplay = createBlock("display_clear");
      start2.nextConnection?.connect(clearDisplay.previousConnection!);
    });

    expect(code).toContain("async def on_start_1():");
    expect(code).toContain("system.stop()");
    expect(code).toContain("async def on_start_2():");
    expect(code).toContain("system.invoke(display.clear,");
    expect(code).toContain("await asyncio.gather(");
    expect(code).toContain("on_start_1(),");
    expect(code).toContain("on_start_2(),");
  });

  it("generates a one-shot timer relative to program start", () => {
    const code = generate(() => {
      const event = createBlock("event_when_timer_greater_than");
      connectNumber(event, "VALUE", 30);
      const stop = createBlock("control_stop");
      event.getInput("DO")?.connection?.connect(stop.previousConnection!);
    });

    expect(code).toContain("async def on_timer_1():");
    expect(code).toContain("while system.elapsed() <= 30:");
    expect(code).not.toContain("time.monotonic() > 30");
    expect(code).toContain("system.stop()");
    expect(code).toContain("await system.wait(0.02)");
  });
});

// Workspace-level code must also be syntactically valid and isolated.
it("does not leak runtime imports between successive workspaces", () => {
  const first = generate(() => {
    const event = createBlock("event_when_program_starts");
    const clear = createBlock("display_clear");
    const stop = createBlock("control_stop");
    event.nextConnection?.connect(clear.previousConnection!);
    clear.nextConnection?.connect(stop.previousConnection!);
  });
  workspace.dispose();
  const second = generate(() => {
    createBlock("event_when_program_starts");
  });
  expect(first).toContain("runtime.system");
  expect(first).toContain("runtime.native.display");
  expect(second).not.toContain("runtime.native.display");
  expect(second).not.toContain("system.stop()");
  for (const code of [first, second]) {
    const result = spawnSync("python3", ["-c", "import ast, sys; ast.parse(sys.stdin.read())"], {
      input: code,
      encoding: "utf8",
    });
    expect(result.status, result.stderr).toBe(0);
  }
});

it("emits definitions for procedures used by event handlers", () => {
  const code = generate(() => {
    const definition = createBlock("procedures_defnoreturn");
    definition.setFieldValue("minha_funcao", "NAME");
    const event = createBlock("event_when_program_starts");
    const call = createBlock("procedures_callnoreturn");
    call.setFieldValue("minha_funcao", "NAME");
    event.nextConnection?.connect(call.previousConnection!);
  });
  expect(code).toMatch(/def minha_funcao\(/);
  expect(code).toContain("minha_funcao()");
  const result = spawnSync("python3", ["-c", "import ast, sys; ast.parse(sys.stdin.read())"], {
    input: code,
    encoding: "utf8",
  });
  expect(result.status, result.stderr).toBe(0);
});

it("emits initial values for workspace variables", () => {
  const code = generate(() => {
    const variable = workspace.getVariableMap().createVariable("contador");
    const event = createBlock("event_when_program_starts");
    const setter = createBlock("variables_set");
    setter.setFieldValue(variable.getId(), "VAR");
    connectNumber(setter, "VALUE", 3);
    event.nextConnection?.connect(setter.previousConnection!);
  });
  expect(code).toContain("contador = None");
  expect(code).toContain("contador = 3");
  const result = spawnSync("python3", ["-c", "import ast, sys; ast.parse(sys.stdin.read())"], {
    input: code,
    encoding: "utf8",
  });
  expect(result.status, result.stderr).toBe(0);
});

it("serializes variables, changes and reads using stable names", () => {
  generate(() => {
    const variable = workspace.getVariableMap().createVariable("contador");
    const start = createBlock("event_when_program_starts");
    const setter = createBlock("variables_set");
    setter.setFieldValue(variable.getId(), "VAR");
    connectNumber(setter, "VALUE", 3);
    start.nextConnection?.connect(setter.previousConnection!);
    const change = createBlock("math_change");
    change.setFieldValue(variable.getId(), "VAR");
    connectNumber(change, "DELTA", 2);
    setter.nextConnection?.connect(change.previousConnection!);
    const show = createBlock("display_show_text");
    const read = createBlock("variables_get");
    read.setFieldValue(variable.getId(), "VAR");
    show.getInput("TEXT")?.connection?.connect(read.outputConnection!);
    change.nextConnection?.connect(show.previousConnection!);
  });
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.variables).toContain("contador");
  expect(program.operations).toMatchObject([
    { operation: "variable.set", name: "contador", value: 3 },
    { operation: "variable.change", name: "contador", value: 2 },
    { operation: "display.show_text", text: { operation: "variable.get", name: "contador" } },
  ]);
});

it("serializes procedures with return values and emits async Python", () => {
  const code = generate(() => {
    const definition = createBlock("procedures_defreturn");
    definition.setFieldValue("resposta", "NAME");
    connectNumber(definition, "RETURN", 42);
    const start = createBlock("event_when_program_starts");
    const show = createBlock("display_show_text");
    const call = createBlock("procedures_callreturn");
    call.setFieldValue("resposta", "NAME");
    show.getInput("TEXT")?.connection?.connect(call.outputConnection!);
    start.nextConnection?.connect(show.previousConnection!);
  });
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.procedures).toMatchObject([{ name: "resposta", parameters: [], returns: true, body: [], return_value: 42 }]);
  expect(program.operations).toMatchObject([{ operation: "display.show_text", text: { operation: "procedure.value", name: "resposta", arguments: [] } }]);
  expect(code).toContain("async def resposta(");
  expect(code).toContain("await resposta()");
  const syntax = spawnSync("python3", ["-c", "import ast,sys;ast.parse(sys.stdin.read())"], { input: code, encoding: "utf8" });
  expect(syntax.status, syntax.stderr).toBe(0);
});

it("preserves procedure arguments in the structured program", () => {
  workspace = new Blockly.Workspace();
  const definition = createBlock("procedures_defreturn");
  definition.setFieldValue("dobro", "NAME");
  definition.loadExtraState?.({ params: [{ name: "entrada" }] });
  connectNumber(definition, "RETURN", 10);
  const start = createBlock("event_when_program_starts");
  const show = createBlock("display_show_text");
  const call = createBlock("procedures_callreturn");
  call.loadExtraState?.({ name: "dobro", params: ["entrada"] });
  connectNumber(call, "ARG0", 5);
  show.getInput("TEXT")?.connection?.connect(call.outputConnection!);
  start.nextConnection?.connect(show.previousConnection!);
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.procedures?.[0].parameters).toEqual(["entrada"]);
  expect(program.operations).toMatchObject([{ operation: "display.show_text", text: {
    operation: "procedure.value", name: "dobro", arguments: [5],
  } }]);
});

it("serializes media and native IMU blocks with the supported contract", () => {
  setSerAssets([{ name: "image.png", sha256: "a".repeat(64), size: 10, kind: "images" }]);
  workspace = new Blockly.Workspace();
  const start = createBlock("event_when_program_starts");
  const image = createBlock("display_show_image");
  image.setFieldValue("image.png", "FILE");
  const show = createBlock("display_show_text");
  const acceleration = createBlock("native_imu_acceleration"); acceleration.setFieldValue("2", "AXIS");
  show.getInput("TEXT")?.connection?.connect(acceleration.outputConnection!);
  start.nextConnection?.connect(image.previousConnection!);
  image.nextConnection?.connect(show.previousConnection!);
  expect(serProgram(Blockly.serialization.workspaces.save(workspace)).operations).toMatchObject([
    { operation: "display.show_image", file: "image.png", loop: false },
    { operation: "display.show_text", text: { operation: "native.read", sensor: "acceleration_m_s2", axis: 2 } },
  ]);
});

it("serializes one-shot timer and start as separate events", () => {
  generate(() => {
    const start = createBlock("event_when_program_starts");
    const clear = createBlock("display_clear");
    start.nextConnection?.connect(clear.previousConnection!);
    const timer = createBlock("event_when_timer_greater_than");
    connectNumber(timer, "VALUE", .1);
    const stop = createBlock("control_stop");
    timer.getInput("DO")?.connection?.connect(stop.previousConnection!);
  });
  const program = serProgram(Blockly.serialization.workspaces.save(workspace));
  expect(program.events).toMatchObject([
    { event: "start", body: [{ operation: "display.clear" }] },
    { event: "timer", seconds: .1, body: [{ operation: "system.stop" }] },
  ]);
});
