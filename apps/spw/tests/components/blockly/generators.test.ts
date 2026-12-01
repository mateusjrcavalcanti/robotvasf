import { spawnSync } from "node:child_process";
import * as Blockly from "blockly/core";
import * as En from "blockly/msg/en";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import "blockly/blocks";

import { registerBlocks } from "../../../src/components/blockly/blocks";
import { pythonGenerator, registerPythonGenerators } from "../../../src/components/blockly/generators";
import { serProgram } from "../../../src/components/blockly/ser-program";
import { HELLO_WORLD_WORKSPACE_JSON } from "../../../src/components/blockly/workspace-templates";
import { clearHubModules, setHubModules } from "../../../src/components/blockly/module-options";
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
  expect(serProgram(HELLO_WORLD_WORKSPACE_JSON)).toEqual({
    version: 1,
    operations: [
      { operation: "display.show_text", text: "olá mundo" },
      { operation: "system.wait", seconds: 2 },
      { operation: "display.clear" },
    ],
  });
});

beforeEach(() => {
  setHubModules([
    { address: 3, kind: "environment", label: "Ambiente 3", available: true },
  ]);
});

afterEach(() => {
  clearHubModules();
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

function toolboxBlockTypes() {
  return toolbox.contents.flatMap((category) => {
    if (!("contents" in category) || !Array.isArray(category.contents)) return [];
    return category.contents.flatMap((item) => ("type" in item ? [item.type] : []));
  });
}

const nativeBlocklyBlocks = new Set([
  "controls_flow_statements",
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
  "native_imu_orientation", "native_imu_acceleration", "native_imu_gyroscope",
  "native_microphone_peak", "native_microphone_capture", "native_speaker_play", "native_speaker_tone",
  "control_forever",
  "control_if",
  "control_if_else",
  "control_repeat",
  "control_stop",
  "control_wait",
  "control_wait_until",
  "display_clear",
  "display_play_video",
  "display_set_position_custom",
  "display_set_position_preset",
  "display_set_size",
  "display_show_image",
  "display_show_text",
  "event_when_program_starts",
  "event_when_timer_greater_than",
  "module_humidity",
  "module_infrared",
  "module_light",
  "module_servo_position",
  "module_stepper_move",
  "module_stepper_stop",
  "module_temperature",
  "operator_is_between",
  "ser_data_read",
  "ser_data_publish",
] as const;

function prepareStandaloneBlock(type: string) {
  const block = createBlock(type);

  for (const input of block.inputList) {
    if (input.connection?.type === Blockly.ConnectionType.INPUT_VALUE) {
      if (input.connection.getCheck()?.includes("Boolean")) {
        input.connection.connect(createBlock("logic_boolean").outputConnection!);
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
  expect(program.operations).toEqual([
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
  expect(program.procedures).toEqual([{ name: "resposta", parameters: [], returns: true, body: [], return_value: 42 }]);
  expect(program.operations).toEqual([{ operation: "display.show_text", text: { operation: "procedure.value", name: "resposta", arguments: [] } }]);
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
  expect(program.operations).toEqual([{ operation: "display.show_text", text: {
    operation: "procedure.value", name: "dobro", arguments: [5],
  } }]);
});

it("serializes media and native IMU blocks with the supported contract", () => {
  workspace = new Blockly.Workspace();
  const start = createBlock("event_when_program_starts");
  const image = createBlock("display_show_image");
  const filename = createBlock("text"); filename.setFieldValue("image.png", "TEXT");
  image.getInput("FILE")?.connection?.connect(filename.outputConnection!);
  const show = createBlock("display_show_text");
  const acceleration = createBlock("native_imu_acceleration"); acceleration.setFieldValue("2", "AXIS");
  show.getInput("TEXT")?.connection?.connect(acceleration.outputConnection!);
  start.nextConnection?.connect(image.previousConnection!);
  image.nextConnection?.connect(show.previousConnection!);
  expect(serProgram(Blockly.serialization.workspaces.save(workspace)).operations).toEqual([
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
  expect(program.events).toEqual([
    { event: "start", body: [{ operation: "display.clear" }] },
    { event: "timer", seconds: .1, body: [{ operation: "system.stop" }] },
  ]);
});
