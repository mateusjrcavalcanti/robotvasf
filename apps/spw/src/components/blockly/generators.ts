import * as Blockly from "blockly/core";
import { Order, pythonGenerator } from "blockly/python";

import { catalog } from "./block-catalog";

import { parseModuleAddress } from "./module-options";

const builtinProcedureDefinition = pythonGenerator.forBlock.procedures_defnoreturn;
const builtinProcedureCall = pythonGenerator.forBlock.procedures_callreturn;
type PythonGenerator = typeof pythonGenerator;
type GeneratorDefinitions = { definitions_: Record<string, string> };

function value(block: Blockly.Block, generator: PythonGenerator, name: string, fallback: string) {
  return generator.valueToCode(block, name, Order.NONE) || fallback;
}

function statements(block: Blockly.Block, generator: PythonGenerator, name: string) {
  return generator.statementToCode(block, name) || "    pass\n";
}

function importRuntime(generator: PythonGenerator, module: string, alias: string) {
  (generator as unknown as GeneratorDefinitions).definitions_[`import_${alias}`] =
    `import runtime.${module} as ${alias}`;
}

function defineImport(generator: PythonGenerator, name: string, statement: string) {
  (generator as unknown as GeneratorDefinitions).definitions_[name] = statement;
}

function substituteCall(
  call: string,
  block: Blockly.Block,
  generator: PythonGenerator,
  boolFields?: string[],
): string {
  const boolSet = new Set(boolFields ?? []);
  return call.replace(
    /"\{(\w+)\}"|\{(\w+)\}/g,
    (_match, quotedName: string | undefined, plainName: string | undefined) => {
      const name = quotedName ?? plainName!;
      if (boolSet.has(name)) {
        return block.getFieldValue(name) === "TRUE" ? "True" : "False";
      }

      const fieldValue = block.getFieldValue(name);
      if (fieldValue !== null && fieldValue !== undefined) {
        if (name === "ADDRESS") {
          return String(parseModuleAddress(fieldValue));
        }
        if (name === "CHANNEL") return String(Number(fieldValue));
        const field = block.getField(name);
        if (field && field instanceof Blockly.FieldDropdown) {
          return JSON.stringify(String(fieldValue));
        }
        if (field && field instanceof Blockly.FieldCheckbox) {
          return fieldValue === "TRUE" ? "True" : "False";
        }
        return fieldValue;
      }

      const input = block.getInput(name);
      if (input && input.connection) {
        const code = generator.valueToCode(block, name, Order.NONE) || "0";
        return code;
      }

      return "0";
    },
  );
}

export function generateEventDrivenPython(workspace: Blockly.Workspace): string {
  pythonGenerator.init(workspace);

  try {
    const topBlocks = workspace.getTopBlocks(true);
    const eventBlocks = topBlocks.filter((b) => b.type.startsWith("event_"));

    if (eventBlocks.length === 0) {
      return "# Nenhum evento configurado. Conecte blocos a um evento (ex: 'quando o programa iniciar').\n";
    }

    // Keep variable declarations emitted by init and definitions referenced by events.
    for (const block of topBlocks) {
      if (block.type === "procedures_defnoreturn" || block.type === "procedures_defreturn") {
        pythonGenerator.blockToCode(block);
      }
    }

    importRuntime(pythonGenerator, "system", "system");
    const globalNames = workspace.getVariableMap().getAllVariables().map(variable => pythonGenerator.getVariableName(variable.getId()));
    const globalLine = globalNames.length ? "    global " + globalNames.join(", ") + "\n" : "";
    const coroutines: string[] = [];
    const coroutineNames: string[] = [];
    let startCount = 0;
    let timerCount = 0;

    for (const block of eventBlocks) {
      if (block.type === "event_when_program_starts") {
        startCount++;
        const name = `on_start_${startCount}`;
        coroutineNames.push(name);

        const nextBlock = block.getNextBlock();
        let body = nextBlock ? (pythonGenerator.blockToCode(nextBlock) as string) : "";
        body = body.trim() ? body.replace(/^/gm, "    ") : "    pass\n";

        coroutines.push(`async def ${name}():\n${globalLine}${body}`);
      } else if (block.type === "event_when_timer_greater_than") {
        timerCount++;
        const name = `on_timer_${timerCount}`;
        coroutineNames.push(name);

        defineImport(pythonGenerator, "import_time", "import time");
        importRuntime(pythonGenerator, "system", "system");

        const limit = value(block, pythonGenerator, "VALUE", "0");
        const body = statements(block, pythonGenerator, "DO");
        const code = `async def ${name}():\n${globalLine}    while system.elapsed() <= ${limit}:\n        await system.wait(0.02)\n${body.replace(/^/gm, "    ")}`;
        coroutines.push(code);
      }
    }

    const defs = (pythonGenerator as unknown as GeneratorDefinitions).definitions_;
    const imports: string[] = ["import asyncio"];
    if (defs) {
      for (const key of Object.keys(defs)) {
        imports.push(defs[key]);
      }
    }

    const mainBody =
      coroutineNames.length > 0
        ? `async def main():\n    system.prepare()\n    await asyncio.gather(\n${coroutineNames.map((n) => `        ${n}(),`).join("\n")}\n    )\n`
        : `async def main():\n    system.prepare()\n`;

    const entrypoint = `if __name__ == "__main__":\n    try:\n        asyncio.run(main())\n    except (KeyboardInterrupt, system.StopProgram):\n        pass\n    finally:\n        system.cleanup()\n`;

    return `${imports.join("\n")}\n\n${coroutines.join("\n\n")}\n\n${mainBody}\n${entrypoint}`;
  } finally {
    pythonGenerator.finish("");
  }
}

export function registerPythonGenerators() {
  const g = pythonGenerator.forBlock;

  // Auto-generate from catalog for all blocks with runtime
  for (const blockDef of catalog.blocks) {
    const { type, runtime } = blockDef;
    if (!runtime) continue;

    g[type] = (block: Blockly.Block, generator: PythonGenerator) => {
      importRuntime(generator, runtime.import, runtime.alias);
      const body = substituteCall(runtime.call, block, generator, runtime.boolFields);
      const call = `${runtime.alias}.${body}`;

      if (blockDef.shape === "value") {
        importRuntime(generator, "system", "system");
        return [`(await system.invoke(${call.replace("(", ", ")})`, Order.ATOMIC] as [string, number];
      }
      if (blockDef.type === "control_wait") return `await ${call}\n`;
      if (blockDef.type === "control_stop") return `${call}\n`;
      importRuntime(generator, "system", "system");
      return `await system.invoke(${call.replace("(", ", ")}\n`;
    };
  }

  for (const type of ["procedures_defnoreturn", "procedures_defreturn"]) {
    g[type] = (block, generator) => {
      const result = builtinProcedureDefinition(block, generator);
      const name = generator.getProcedureName(block.getFieldValue("NAME"));
      const definitions = (generator as unknown as GeneratorDefinitions).definitions_;
      if (definitions["%" + name]) definitions["%" + name] = definitions["%" + name].replace(/^def /, "async def ");
      return result;
    };
  }
  g.procedures_callreturn = (block, generator) => {
    const result = builtinProcedureCall(block, generator) as [string, number];
    return [`(await ${result[0]})`, Order.ATOMIC];
  };

  // Manual generators (override auto-gen for complex blocks)
  g.event_when_program_starts = () => "# Program start\n";
  g.event_when_timer_greater_than = (block, generator) => {
    defineImport(generator as PythonGenerator, "import_time", "import time");
    importRuntime(generator as PythonGenerator, "system", "system");
    const limit = value(block, generator as PythonGenerator, "VALUE", "0");
    const body = statements(block, generator as PythonGenerator, "DO");
    return `while system.elapsed() <= ${limit}:\n    await system.wait(0.02)\n${body}`;
  };

  g.control_repeat = (block, generator) => {
    importRuntime(generator as PythonGenerator, "system", "system");
    return `for _ in range(int(${value(block, generator as PythonGenerator, "TIMES", "0")})):\n${statements(block, generator as PythonGenerator, "DO")}    await system.wait(0.001)\n`;
  };
  g.control_forever = (block, generator) => {
    importRuntime(generator as PythonGenerator, "system", "system");
    return `while True:\n${statements(block, generator as PythonGenerator, "DO")}    await system.wait(0.01)\n`;
  };
  g.control_if = (block, generator) =>
    `if ${value(block, generator as PythonGenerator, "COND", "False")}:\n${statements(block, generator as PythonGenerator, "DO")}`;
  g.control_if_else = (block, generator) =>
    `if ${value(block, generator as PythonGenerator, "COND", "False")}:\n${statements(block, generator as PythonGenerator, "DO")}else:\n${statements(block, generator as PythonGenerator, "ELSE")}`;
  g.control_wait_until = (block, generator) => {
    importRuntime(generator as PythonGenerator, "system", "system");
    return `while not (${value(block, generator as PythonGenerator, "COND", "False")}):\n    await system.wait(0.05)\n`;
  };

  g.operator_is_between = (block, generator) => {
    const item = value(block, generator as PythonGenerator, "VALUE", "0");
    return [
      `(${value(block, generator as PythonGenerator, "LOW", "0")} <= ${item} <= ${value(block, generator as PythonGenerator, "HIGH", "100")})`,
      Order.NONE,
    ];
  };

  pythonGenerator.workspaceToCode = (workspace: Blockly.Workspace) => {
    return generateEventDrivenPython(workspace);
  };
}

export { pythonGenerator };
