import * as Blockly from "blockly/core";
import { Order, pythonGenerator } from "blockly/python";

import { serProgram } from "./ser-program";
import { catalog } from "./block-catalog";

import { modulePreferences, parseModuleAddress, servoPreset } from "./module-options";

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

function indentBody(code: string, spaces: number) {
  const lines = code.trimEnd().split("\n");
  const indentation = Math.min(...lines.filter(line => line.trim()).map(line => line.match(/^ */)?.[0].length ?? 0));
  return lines.map(line => line.trim() ? " ".repeat(spaces) + line.slice(indentation) : "").join("\n") + "\n";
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
      if (name === "OBJECT_LABEL") return block.getFieldValue("LABEL_MODE") === "expression" ? value(block, generator, "OBJECT", "''") : JSON.stringify(String(block.getFieldValue("CLASS")));
      if (name === "BLOCK_ID") return JSON.stringify(block.id);
      if (boolSet.has(name)) {
        return block.getFieldValue(name) === "TRUE" ? "True" : "False";
      }

      if (name === "MOTION_DURATION") return block.getFieldValue("MODE") === "timed" ? value(block,generator,"SECONDS","1") : "0";
      if (name === "DIRECTION" && block.type === "module_stepper_run") return String(Number(block.getFieldValue("DIRECTION")));
      if (name === "STEPS_PER_TURN") return String(modulePreferences(Number(block.getFieldValue("ADDRESS"))).stepsPerTurn ?? 4096);
      if (name === "SERVO_POSITION") return block.getFieldValue("MODE") === "preset" ? String(servoPreset(Number(block.getFieldValue("ADDRESS")), String(block.getFieldValue("SIDE")))) : value(block, generator, "VALUE", "90");
      if (name === "SERVO_ANGLE") return String(servoPreset(Number(block.getFieldValue("ADDRESS")), String(block.getFieldValue("SIDE"))));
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
  const occurrenceRead = workspace.getAllBlocks(false).some(block => block.getFieldValue("SAMPLE_SOURCE") === "event");
  const hasResources = workspace.getAllBlocks(false).some(block => catalog.blocks.find(item => item.type === block.type)?.args.some(arg => arg.kind === "module_address" && /^[a-zA-Z]/.test(String(block.getFieldValue(arg.name) ?? ""))));
  const extended = workspace.getAllBlocks(false).some(block => block.type === "module_stepper_run") || hasResources || occurrenceRead || workspace.getAllBlocks(false).some(block => Number(block.getFieldValue("HYSTERESIS") ?? 0) !== 0) || workspace.getTopBlocks(false).some(block => block.type.startsWith("event_") &&
    (!new Set(["event_when_program_starts", "event_when_timer_greater_than", "event_when_ir_detected", "event_when_loud_sound", "event_when_light", "event_when_temperature", "event_when_humidity", "event_when_tilted", "event_when_turning", "event_when_vision_object", "event_when_classified", "event_when_segment_area", "event_when_pose", "event_when_gesture", "event_when_track_region", "event_when_color", "event_when_motion"]).has(block.type) ||
      (block.getFieldValue("TRANSITION") && block.getFieldValue("TRANSITION") !== "rising") ||
      block.getFieldValue("COMPARE") === "change" || block.getFieldValue("LEVEL") === "change" ||
      (block.getFieldValue("STABLE_SECONDS") != null && Number(block.getFieldValue("STABLE_SECONDS")) !== .05) ||
      (block.getFieldValue("SAMPLE_INTERVAL") != null && Number(block.getFieldValue("SAMPLE_INTERVAL")) !== .1)));
  if (extended) {
    const program = serProgram(Blockly.serialization.workspaces.save(workspace));
    return `import asyncio\nimport json\nimport runtime.system as system\n\nasync def main():\n    await system.execute_program(json.loads(${JSON.stringify(JSON.stringify(program))}))\n\nasyncio.run(main())\n`;
  }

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
        body = indentBody(body.trim() ? body : "pass", 4);

        coroutines.push(`async def ${name}():\n${globalLine}${body}`);
      } else if (block.type === "event_when_timer_greater_than") {
        timerCount++;
        const name = `on_timer_${timerCount}`;
        coroutineNames.push(name);

        defineImport(pythonGenerator, "import_time", "import time");
        importRuntime(pythonGenerator, "system", "system");

        const limit = value(block, pythonGenerator, "VALUE", "0");
        const body = statements(block, pythonGenerator, "DO");
        const code = `async def ${name}():\n${globalLine}    while system.elapsed() <= ${limit}:\n        await system.wait(0.02)\n${indentBody(body, 8)}`;
        coroutines.push(code);
      } else if (block.type === "event_when_ir_detected" || block.type === "event_when_loud_sound") {
        importRuntime(pythonGenerator, "learning", "learning");
        const name = `on_detection_${coroutineNames.length + 1}`;
        coroutineNames.push(name);
        const sensor = block.type === "event_when_ir_detected" ? parseModuleAddress(block.getFieldValue("ADDRESS")) : "None";
        const body = indentBody(statements(block, pythonGenerator, "DO"), 8);
        coroutines.push(`async def ${name}():\n${globalLine}    async for _ in learning.detection_events(${sensor}):\n${body}`);
      } else if ([
        "event_when_light",
        "event_when_temperature",
        "event_when_humidity",
        "event_when_tilted",
        "event_when_turning",
        "event_when_vision_object",
        "event_when_classified",
        "event_when_segment_area",
        "event_when_pose",
        "event_when_gesture",
        "event_when_track_region",
        "event_when_color",
        "event_when_motion",
      ].includes(block.type)) {
        importRuntime(pythonGenerator, "learning", "learning");
        importRuntime(pythonGenerator, "system", "system");
        const name = `on_event_${coroutineNames.length + 1}`;
        coroutineNames.push(name);
        let predicate = "learning.tilted, \"forward\"";
        let conditionExpression: string | null = null;
        if (block.type === "event_when_light") {
          predicate = `learning.light, ${parseModuleAddress(block.getFieldValue("ADDRESS"))}, ${JSON.stringify(String(block.getFieldValue("LEVEL")))}, ${value(block, pythonGenerator, "LIMIT", "50")}`;
        } else if (block.type === "event_when_temperature" || block.type === "event_when_humidity") {
          const fn = block.type === "event_when_temperature" ? "temperature" : "humidity";
          predicate = `learning.${fn}, ${parseModuleAddress(block.getFieldValue("ADDRESS"))}, ${JSON.stringify(String(block.getFieldValue("COMPARE")))}, ${value(block, pythonGenerator, "LIMIT", "0")}`;
        } else if (block.type === "event_when_tilted" || block.type === "event_when_turning") {
          const fn = block.type === "event_when_tilted" ? "tilted" : "turning";
          predicate = `learning.${fn}, ${JSON.stringify(String(block.getFieldValue("SIDE")))}`;
        } else if (block.type === "event_when_vision_object") {
          importRuntime(pythonGenerator, "vision.objects", "vision_objects");
          predicate = `vision_objects.sees_label, ${JSON.stringify(String(block.getFieldValue("CLASS")))}`;
        } else if (block.type === "event_when_classified") {
          importRuntime(pythonGenerator, "vision.classification", "vision_classification");
          predicate = `vision_classification.metric_region, "matches", ${value(block, pythonGenerator, "TARGET", "''")}`;
        } else if (block.type === "event_when_segment_area") {
          importRuntime(pythonGenerator, "vision.segmentation", "vision_segmentation");
          conditionExpression = `(await system.invoke(vision_segmentation.metric, ${Number(block.getFieldValue("CLASS"))}, "area_percent")) > ${value(block, pythonGenerator, "LIMIT", "0")}`;
        } else if (block.type === "event_when_pose") {
          importRuntime(pythonGenerator, "vision.poses", "vision_poses");
          predicate = "vision_poses.metric, \"count\"";
        } else if (block.type === "event_when_gesture") {
          importRuntime(pythonGenerator, "vision.poses", "vision_poses");
          predicate = `vision_poses.metric, "gesture", 0, 0, 0, ${JSON.stringify(String(block.getFieldValue("GESTURE")))}`;
        } else if (block.type === "event_when_track_region") {
          importRuntime(pythonGenerator, "vision.tracking", "vision_tracking");
          conditionExpression = `await system.invoke(vision_tracking.metric, ${JSON.stringify(String(block.getFieldValue("CLASS")))}, ${JSON.stringify(String(block.getFieldValue("METRIC")))}, (${value(block, pythonGenerator, "X", "0")}, ${value(block, pythonGenerator, "Y", "0")}, ${value(block, pythonGenerator, "WIDTH", "100")}, ${value(block, pythonGenerator, "HEIGHT", "100")}))`;
        } else if (block.type === "event_when_color" || block.type === "event_when_motion") {
          importRuntime(pythonGenerator, "vision.conventional", "vision_conventional");
          predicate = block.type === "event_when_color"
            ? `vision_conventional.measure, "color", "present", ${JSON.stringify(String(block.getFieldValue("TARGET")))}`
            : "vision_conventional.measure, \"motion\", \"present\"";
        }
        const body = indentBody(statements(block, pythonGenerator, "DO"), 8);
        coroutines.push(`async def ${name}():\n${globalLine}    async def _condition():\n        return ${conditionExpression ?? `await system.invoke(${predicate})`}\n    async for _ in learning.condition_events(_condition):\n${body}`);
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

  for (const block of catalog.blocks.filter(block => block.type.startsWith("event_"))) {
    g[block.type] ??= () => "# Evento executado pelo interpretador SER\n";
  }
  // Manual generators (override auto-gen for complex blocks)
  g.event_when_program_starts = () => "# Program start\n";
  g.event_when_timer_greater_than = (block, generator) => {
    defineImport(generator as PythonGenerator, "import_time", "import time");
    importRuntime(generator as PythonGenerator, "system", "system");
    const limit = value(block, generator as PythonGenerator, "VALUE", "0");
    const body = statements(block, generator as PythonGenerator, "DO");
    return `while system.elapsed() <= ${limit}:\n    await system.wait(0.02)\n${body}`;
  };

  g.event_when_ir_detected = () => "# Evento de infravermelho\n";
  g.event_when_loud_sound = () => "# Evento de som\n";
  g.event_when_light = () => "# Evento de luminosidade\n";
  g.event_when_temperature = () => "# Evento de temperatura\n";
  g.event_when_humidity = () => "# Evento de umidade\n";
  g.event_when_tilted = () => "# Evento de inclinação\n";
  g.event_when_turning = () => "# Evento de giro\n";
  g.event_when_vision_object = () => "# Evento de visão computacional\n";
  g.event_when_classified = () => "# Evento de classificação\n";
  g.event_when_segment_area = () => "# Evento de segmentação\n";
  g.event_when_pose = () => "# Evento de pose\n";
  g.event_when_gesture = () => "# Evento de gesto\n";
  g.event_when_track_region = () => "# Evento de travessia de região\n";
  g.event_when_color = () => "# Evento de cor\n";
  g.event_when_motion = () => "# Evento de movimento\n";
  g.vision_imagenet_class = block => [JSON.stringify(String(block.getFieldValue("CLASS"))), Order.ATOMIC];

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

  g.list_get_item = (block, generator) => {
    const index = value(block, generator as PythonGenerator, "INDEX", "1");
    const list = value(block, generator as PythonGenerator, "LIST", "[]");
    return [`(${list}[int(${index}) - 1])`, Order.ATOMIC];
  };

  g.list_contains = (block, generator) => {
    const list = value(block, generator as PythonGenerator, "LIST", "[]");
    const item = value(block, generator as PythonGenerator, "ITEM", "None");
    return [`(${item} in ${list})`, Order.RELATIONAL];
  };

  pythonGenerator.workspaceToCode = (workspace: Blockly.Workspace) => {
    return generateEventDrivenPython(workspace);
  };
}

export { pythonGenerator };
