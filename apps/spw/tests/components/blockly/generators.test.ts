import { spawnSync } from "node:child_process";
import * as Blockly from "blockly/core";
import * as En from "blockly/msg/en";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import "blockly/blocks";

import { registerBlocks } from "../../../src/components/blockly/blocks";
import { pythonGenerator, registerPythonGenerators } from "../../../src/components/blockly/generators";
import { clearHubModules, setHubModules } from "../../../src/components/blockly/module-options";
import { toolbox } from "../../../src/components/blockly/toolbox";

let workspace: Blockly.Workspace;

beforeAll(() => {
  const locale = En as unknown as Record<string, unknown>;
  Blockly.setLocale((locale.default ?? locale) as Record<string, string>);
  registerBlocks();
  registerPythonGenerators();
});

beforeEach(() => {
  setHubModules([
    { address: 80, kind: "semaphore", label: "Semáforo 80", available: true },
    { address: 142, kind: "environment", label: "Ambiente 142", available: true },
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
  "module_semaphore",
  "module_temperature",
  "operator_is_between",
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
    ["module_temperature", "environment.get_temperature(142)"],
    ["module_humidity", "environment.get_humidity(142)"],
    ["module_semaphore", "semaphore.set_colors(80, red=True, yellow=False, green=False)"],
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
      createBlock("module_semaphore");
    });

    expect(code).toContain("Nenhum evento configurado");
    expect(code).not.toContain("semaphore.set_colors(");
  });

  it("generates code for multiple start events running in parallel", () => {
    const code = generate(() => {
      const start1 = createBlock("event_when_program_starts");
      const semaphore = createBlock("module_semaphore");
      start1.nextConnection?.connect(semaphore.previousConnection!);

      const start2 = createBlock("event_when_program_starts");
      const clearDisplay = createBlock("display_clear");
      start2.nextConnection?.connect(clearDisplay.previousConnection!);
    });

    expect(code).toContain("async def on_start_1():");
    expect(code).toContain("semaphore.set_colors(80, red=True, yellow=False, green=False)");
    expect(code).toContain("async def on_start_2():");
    expect(code).toContain("display.clear()");
    expect(code).toContain("await asyncio.gather(");
    expect(code).toContain("on_start_1(),");
    expect(code).toContain("on_start_2(),");
  });

  it("generates timer event loops with nested body and wait", () => {
    const code = generate(() => {
      const event = createBlock("event_when_timer_greater_than");
      connectNumber(event, "VALUE", 30);
      const semaphore = createBlock("module_semaphore");
      semaphore.setFieldValue("TRUE", "GREEN");
      semaphore.setFieldValue("FALSE", "RED");
      event.getInput("DO")?.connection?.connect(semaphore.previousConnection!);
    });

    expect(code).toContain("async def on_timer_1():");
    expect(code).toContain("while True:");
    expect(code).toContain("if time.monotonic() > 30:");
    expect(code).toContain("semaphore.set_colors(80, red=False, yellow=False, green=True)");
    expect(code).toContain("system.wait(0.1)");
  });
});

// Workspace-level code must also be syntactically valid and isolated.
it("does not leak runtime imports between successive workspaces", () => {
  const first = generate(() => {
    const event = createBlock("event_when_program_starts");
    const semaphore = createBlock("module_semaphore");
    event.nextConnection?.connect(semaphore.previousConnection!);
  });
  workspace.dispose();
  const second = generate(() => {
    createBlock("event_when_program_starts");
  });
  expect(first).toContain("runtime.devices.semaphore");
  expect(second).not.toContain("semaphore");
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
