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

it.each(catalog.blocks.filter(block => block.category !== null))(
  "$type produz programa aceito pelo contrato Python real",
  definition => {
    const workspace = new Blockly.Workspace();
    try {
      const block = workspace.newBlock(definition.type);
      if (definition.type === "event_when_program_starts") {
        const display = workspace.newBlock("display_clear");
        block.nextConnection!.connect(display.previousConnection!);
      }
      for (const arg of definition.args) {
        if (!["value_number", "value_string", "value_boolean"].includes(arg.kind)) continue;
        const input = workspace.newBlock(arg.kind === "value_boolean" ? "logic_boolean" : arg.kind === "value_string" ? "text" : "math_number");
        if (arg.kind === "value_number") input.setFieldValue("1", "NUM");
        if (arg.kind === "value_string") input.setFieldValue("SER", "TEXT");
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
      const program = serProgram(Blockly.serialization.workspaces.save(workspace));
      const result = spawnSync(resolve("../ser/.venv/bin/python"), ["-c",
        "import sys; from runtime.program import Program; Program.model_validate_json(sys.stdin.read())"], {
        input: JSON.stringify(program), encoding: "utf8", env: { ...process.env, PYTHONPATH: resolve("../ser/src") },
      });
      expect(result.error).toBeUndefined();
      expect(result.status, result.stderr).toBe(0);
    } finally { workspace.dispose(); }
  },
);
