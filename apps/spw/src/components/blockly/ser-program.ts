import * as Blockly from "blockly/core";

const sensors: Record<string, string> = {
  module_temperature: "temperature_c", module_humidity: "humidity_percent",
  module_light: "light_percent", module_infrared: "infrared",
};
type Value = string | number | boolean | null | { operation: string; [key: string]: unknown };

type ProcedureBlock = Blockly.Block & {
  getProcedureDef?: () => [string, string[], boolean];
  getProcedureCall?: () => string;
};
function variableName(block: Blockly.Block) {
  const field = block.getField("VAR");
  const variable = field instanceof Blockly.FieldVariable ? field.getVariable() : null;
  if (!variable) throw Error("Variável não definida.");
  return variable.getName();
}
function procedureName(block: Blockly.Block) {
  const name = (block as ProcedureBlock).getProcedureCall?.();
  if (!name) throw Error("Procedimento não definido.");
  return name;
}
function procedureArguments(block: Blockly.Block) {
  return block.inputList.filter(input => /^ARG\d+$/.test(input.name))
    .map(input => value(block.getInputTargetBlock(input.name)));
}

function value(block: Blockly.Block | null): Value {
  if (!block) throw Error("Há um valor obrigatório vazio no programa.");
  if (block.type === "ser_data_read") return { operation: "data.read",
    channel: value(block.getInputTargetBlock("CHANNEL")), default: value(block.getInputTargetBlock("DEFAULT")) };
  if (block.type === "text") return String(block.getFieldValue("TEXT"));
  if (block.type === "math_number") return Number(block.getFieldValue("NUM"));
  if (block.type === "logic_boolean") return block.getFieldValue("BOOL") === "TRUE";
  if (block.type.startsWith("native_imu_") || block.type === "native_microphone_peak") {
    const sensor = block.type === "native_imu_orientation" ? String(block.getFieldValue("SENSOR")) :
      block.type === "native_imu_acceleration" ? "acceleration_m_s2" :
      block.type === "native_imu_gyroscope" ? "gyroscope_deg_s" : "microphone_peak";
    return { operation: "native.read", sensor, axis: Number(block.getFieldValue("AXIS") ?? 0) };
  }
  if (sensors[block.type]) return {
    operation: "module.read", address: Number(block.getFieldValue("ADDRESS")),
    sensor: sensors[block.type], channel: Number(block.getFieldValue("CHANNEL") ?? 0),
  };
  if (block.type === "variables_get") return { operation: "variable.get", name: variableName(block) };
  if (block.type === "procedures_callreturn") return { operation: "procedure.value",
    name: procedureName(block), arguments: procedureArguments(block) };
  const operands: Record<string, [string, string[]]> = {
    math_arithmetic: [block.getFieldValue("OP"), ["A", "B"]],
    logic_compare: [block.getFieldValue("OP"), ["A", "B"]],
    logic_operation: [block.getFieldValue("OP"), ["A", "B"]],
    logic_negate: ["NOT", ["BOOL"]],
    logic_ternary: ["TERNARY", ["IF", "THEN", "ELSE"]],
    math_random_int: ["RANDOM_INT", ["FROM", "TO"]],
    math_single: [block.getFieldValue("OP"), ["NUM"]],
    math_round: [block.getFieldValue("OP"), ["NUM"]],
    math_modulo: ["MODULO", ["DIVIDEND", "DIVISOR"]],
    math_constrain: ["CONSTRAIN", ["VALUE", "LOW", "HIGH"]],
    operator_is_between: ["BETWEEN", ["VALUE", "LOW", "HIGH"]],
  };
  if (block.type === "text_join") {
    return { operation: "operator", function: "JOIN",
      values: block.inputList.filter(input => input.name.startsWith("ADD"))
        .map(input => value(block.getInputTargetBlock(input.name))) };
  }
  const operand = operands[block.type];
  if (operand) return { operation: "operator", function: operand[0],
    values: operand[1].map(input => value(block.getInputTargetBlock(input))) };
  throw Error(`Valor ainda não suportado: ${block.type}`);
}

function sequence(first: Blockly.Block | null, depth = 0): object[] {
  if (depth > 20) throw Error("Programa excede a profundidade suportada.");
  const operations: object[] = [];
  let block = first;
  while (block) {
    const input = (name: string) => value(block!.getInputTargetBlock(name));
    const body = (name: string) => sequence(block!.getInputTargetBlock(name), depth + 1);
    switch (block.type) {
      case "ser_data_publish": operations.push({ operation: "data.publish", channel: input("CHANNEL"), value: input("VALUE") }); break;
      case "native_microphone_capture": operations.push({ operation: "audio.capture", seconds: input("SECONDS") }); break;
      case "native_speaker_play": operations.push({ operation: "audio.play", file: input("FILE") }); break;
      case "native_speaker_tone": operations.push({ operation: "audio.tone" }); break;
      case "variables_set":
      case "math_change": operations.push({
        operation: block.type === "variables_set" ? "variable.set" : "variable.change",
        name: variableName(block), value: input(block.type === "variables_set" ? "VALUE" : "DELTA"),
      }); break;
      case "procedures_callnoreturn": operations.push({
        operation: "procedure.call", name: procedureName(block), arguments: procedureArguments(block),
      }); break;
      case "procedures_ifreturn": operations.push({
        operation: "procedure.return", condition: input("CONDITION"),
        value: block.getInputTargetBlock("VALUE") ? input("VALUE") : null,
      }); break;
      case "display_show_text": operations.push({ operation: "display.show_text", text: input("TEXT") }); break;
      case "display_clear": operations.push({ operation: "display.clear" }); break;
      case "display_show_image":
      case "display_play_video": operations.push({ operation: block.type === "display_show_image" ? "display.show_image" : "display.play_video",
        file: input("FILE"), loop: block.getFieldValue("LOOP") === "TRUE" }); break;
      case "display_set_position_custom": operations.push({ operation: "display.position", position: "custom", x: input("X"), y: input("Y") }); break;
      case "display_set_position_preset": {
        const positions: Record<string, string> = { superior_esquerdo: "top_left", superior_centro: "top_center", superior_direito: "top_right",
          meio_esquerdo: "middle_left", centro: "center", meio_direito: "middle_right",
          inferior_esquerdo: "bottom_left", inferior_centro: "bottom_center", inferior_direito: "bottom_right" };
        operations.push({ operation: "display.position", position: positions[String(block.getFieldValue("POS"))] }); break;
      }
      case "display_set_size": operations.push({ operation: "display.size", width: input("WIDTH"), height: input("HEIGHT") }); break;
      case "control_wait": operations.push({ operation: "system.wait", seconds: input("DURATION") }); break;
      case "control_stop": operations.push({ operation: "system.stop" }); break;
      case "control_repeat": operations.push({ operation: "control.repeat", times: input("TIMES"), body: body("DO") }); break;
      case "control_forever": operations.push({ operation: "control.forever", body: body("DO") }); break;
      case "control_if":
      case "control_if_else": operations.push({ operation: "control.if", condition: input("COND"),
        body: body("DO"), otherwise: block.type === "control_if_else" ? body("ELSE") : [] }); break;
      case "control_wait_until": operations.push({ operation: "control.wait_until", condition: input("COND") }); break;
      case "module_stepper_move":
      case "module_stepper_stop":
      case "module_servo_position": {
        const actions: Record<string, string> = { module_stepper_move: "stepper.move",
          module_stepper_stop: "stepper.stop", module_servo_position: "servo.position" };
        operations.push({ operation: actions[block.type], address: Number(block.getFieldValue("ADDRESS")),
          value: block.type === "module_stepper_stop" ? 0 : input("VALUE") });
        break;
      }
      default: throw Error(`Bloco ainda não executável: ${block.type}`);
    }
    block = block.getNextBlock();
  }
  return operations;
}

export type SerProgram = {
  version: number; operations?: object[]; events?: object[]; variables?: string[];
  procedures?: { name: string; parameters: string[]; returns: boolean; body: object[]; return_value: Value }[];
};
export function serProgram(json: Record<string, unknown>): SerProgram {
  const workspace = new Blockly.Workspace();
  try {
    Blockly.serialization.workspaces.load(json, workspace);
    const topBlocks = workspace.getTopBlocks(true);
    const starts = topBlocks.filter(block => block.type === "event_when_program_starts");
    const timers = topBlocks.filter(block => block.type === "event_when_timer_greater_than");
    if (!starts.length && !timers.length) throw Error("Configure um evento de início ou temporizador.");
    const procedures = topBlocks.filter(block => ["procedures_defnoreturn", "procedures_defreturn"].includes(block.type))
      .map(block => {
        const info = (block as ProcedureBlock).getProcedureDef?.();
        if (!info) throw Error("Definição de procedimento inválida.");
        const result = block.getInputTargetBlock("RETURN");
        return { name: info[0], parameters: info[1], returns: info[2],
          body: sequence(block.getInputTargetBlock("STACK")), return_value: result ? value(result) : null };
      });
    const variables = workspace.getVariableMap().getAllVariables().map(variable => variable.getName());
    const shared = { version: 1, ...(variables.length ? { variables } : {}),
      ...(procedures.length ? { procedures } : {}) };
    if (starts.length === 1 && !timers.length) return { ...shared, operations: sequence(starts[0].getNextBlock()) };
    return { ...shared, events: [
      ...starts.map(block => ({ event: "start", body: sequence(block.getNextBlock()) })),
      ...timers.map(block => ({ event: "timer", seconds: value(block.getInputTargetBlock("VALUE")),
        body: sequence(block.getInputTargetBlock("DO")) })),
    ] };
  } finally { workspace.dispose(); }
}
