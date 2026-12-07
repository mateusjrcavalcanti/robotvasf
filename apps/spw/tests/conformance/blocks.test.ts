import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import * as Blockly from "blockly/core";
import * as En from "blockly/msg/en";
import "blockly/blocks";
import { beforeAll, afterAll, expect, it } from "vitest";
import { catalog } from "../../src/components/blockly/block-catalog";
import { registerBlocks } from "../../src/components/blockly/blocks";
import { serProgram } from "../../src/components/blockly/ser-program";
import { clearHubModules, setHubModules } from "../../src/components/blockly/module-options";

beforeAll(() => {
  const locale = En as unknown as Record<string, unknown>;
  Blockly.setLocale((locale.default ?? locale) as Record<string, string>);
  registerBlocks();
  setHubModules([
    { address: 3, kind: "environment", available: true },
    { address: 8, kind: "infravermelho", available: true },
    { address: 16, kind: "motor_de_passo", available: true },
    { address: 32, kind: "servomotor", available: true },
  ]);
});
afterAll(clearHubModules);

const definitions = catalog.blocks.filter(block => block.category !== null);
const validationErrors = new Map<string, string | null>();
beforeAll(() => {
  const programs = definitions.map(definition => {
    try {
      return { type: definition.type, program: compileBlock(definition) };
    } catch (error) {
      throw new Error(`Falha ao compilar ${definition.type}`, { cause: error });
    }
  });
  const result = spawnSync(resolve("../ser/.venv/bin/python"), ["-c", `
import json, sys
from runtime.program import Program
results = {}
for item in json.load(sys.stdin):
    try:
        Program.model_validate(item["program"])
        results[item["type"]] = None
    except Exception as error:
        results[item["type"]] = str(error)
print(json.dumps(results))
`], {
    input: JSON.stringify(programs), encoding: "utf8", timeout: 15000,
    env: { ...process.env, PYTHONPATH: resolve("../ser/src") },
  });
  expect(result.error, result.stderr).toBeUndefined();
  expect(result.status, result.stderr).toBe(0);
  for (const [type, error] of Object.entries(JSON.parse(result.stdout))) {
    validationErrors.set(type, error as string | null);
  }
}, 20000);

it.each(definitions)("$type produz programa aceito pelo contrato Python real", definition => {
  expect(validationErrors.has(definition.type)).toBe(true);
  expect(validationErrors.get(definition.type), definition.type).toBeNull();
});

function compileBlock(definition: (typeof definitions)[number]) {
  const workspace = new Blockly.Workspace();
  try {
    const block = workspace.newBlock(definition.type);
    if (definition.type === "event_when_program_starts") {
      const display = workspace.newBlock("display_clear");
      block.nextConnection!.connect(display.previousConnection!);
    }
    for (const arg of definition.args) {
      if (!["value_number", "value_string", "value_boolean", "value_list", "value_any"].includes(arg.kind)) continue;
      const input = workspace.newBlock(
        arg.kind === "value_boolean" ? "logic_boolean"
          : arg.kind === "value_string" || arg.kind === "value_any" ? "text"
          : arg.kind === "value_list" ? "lists_create_with"
          : "math_number",
      );
      if (arg.kind === "value_number") input.setFieldValue("1", "NUM");
      if (arg.kind === "value_string" || arg.kind === "value_any") input.setFieldValue("SER", "TEXT");
      if (arg.kind === "value_list") {
        for (const slot of input.inputList.filter((entry) => /^ADD\d+$/.test(entry.name))) {
          const item = workspace.newBlock("text");
          item.setFieldValue("pessoa", "TEXT");
          slot.connection?.connect(item.outputConnection!);
        }
      }
      block.getInput(arg.name)?.connection?.connect(input.outputConnection!);
    }
    if (definition.shape !== "hat") {
      const start = workspace.newBlock("event_when_program_starts");
      if (block.outputConnection) {
        const display = workspace.newBlock("display_show_text");
        display.getInput("TEXT")!.connection!.connect(block.outputConnection);
        start.nextConnection!.connect(display.previousConnection!);
      } else start.nextConnection!.connect(block.previousConnection!);
    }
    return serProgram(Blockly.serialization.workspaces.save(workspace));
  } finally { workspace.dispose(); }
}
