import * as Blockly from "blockly/core";
import { migrateMediaWorkspace } from "./migrate-media-workspace";
import { modulePreferences, servoPreset } from "./module-options";
import { rememberAssetNames } from "./asset-options";
import { analyzeWorkspaceVision, visionModeLabel, type VisionMode } from "../../lib/vision";
import { resourcesOf, mappingKeyOf, usedResources } from "../../lib/project-modules";
import type { ProgramV1, ShowText } from "../../lib/generated/program-v1";

function moduleReference(value: unknown): string | number {
  const text = String(value ?? "");
  return /^\d+$/.test(text) ? Number(text) : text;
}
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
  const result = valueContent(block);
  return result && typeof result === "object" ? { ...result, block_id: block.id, ...(block.getFieldValue("SAMPLE_SOURCE") === "event" ? { sample_source: "event" } : {}) } : result;
}

function valueContent(block: Blockly.Block): Value {
  if (block.type === "module_stepper_read") return {operation:"stepper.read",address:moduleReference(block.getFieldValue("ADDRESS")),metric:String(block.getFieldValue("METRIC"))};
  if (block.type === "ser_data_read") return { operation: "data.read",
    channel: value(block.getInputTargetBlock("CHANNEL")), default: value(block.getInputTargetBlock("DEFAULT")) };
  if (block.type === "text") return String(block.getFieldValue("TEXT"));
  if (block.type === "vision_imagenet_class") return String(block.getFieldValue("CLASS"));
  if (block.type === "math_number") return Number(block.getFieldValue("NUM"));
  if (block.type === "logic_boolean") return block.getFieldValue("BOOL") === "TRUE";
  const field = (name: string) => String(block.getFieldValue(name));
  const comparison = (operation: string, reading: Value, limit: Value): Value =>
    ({ operation: "operator", function: operation, values: [reading, limit] });
  const readings: Record<string, string> = {
    learning_light: "light_percent", learning_temperature: "temperature_c", learning_humidity: "humidity_percent",
  };
  if (readings[block.type]) {
    const operation = block.type === "learning_light" ? field("LEVEL") === "bright" ? "GTE" : "LT"
      : field("COMPARE") === "above" ? "GT" : "LT";
    return comparison(operation, { operation: "module.read", address: moduleReference(field("ADDRESS")),
      sensor: readings[block.type] }, value(block.getInputTargetBlock("LIMIT")));
  }
  const orientation: Record<string, string> = {
    learning_tilt: "orientation.tilted", learning_turning: "orientation.turning", learning_turned: "orientation.turned",
  };
  if (orientation[block.type]) return { operation: orientation[block.type], side: field("SIDE"),
    ...(block.type === "learning_turned" ? { angle: Number(field("ANGLE")) } : {}) };
  if (block.type === "learning_camera_sees" || block.type === "learning_camera_count") {
    const label = value(block.getInputTargetBlock("OBJECT"));
    return { operation: block.type === "learning_camera_sees" ? "camera.sees" : "camera.count", label };
  }
  if (block.type === "vision_object_sees" || block.type === "vision_object_count") {
    return {
      operation: block.type === "vision_object_sees" ? "camera.sees" : "camera.count",
      label: block.getFieldValue("LABEL_MODE") === "expression" ? value(block.getInputTargetBlock("OBJECT")) : field("CLASS"),
    };
  }
  if (block.type === "vision_object_position" || block.type === "vision_object_confidence" || block.type === "vision_object_area") {
    const metric = block.type === "vision_object_position" ? field("AXIS")
      : block.type === "vision_object_confidence" ? field("METRIC") : "area";
    return {
      operation: "vision.object.metric",
      label: field("CLASS"),
      selection: field("SELECT"),
      metric,
    };
  }
  if (block.type === "vision_object_list") {
    return {
      operation: "vision.object.list",
      min_confidence: value(block.getInputTargetBlock("MIN_CONF")),
    };
  }
  if (block.type === "vision_classify_region") {
    return { operation: "vision.classification.region",
      x: value(block.getInputTargetBlock("X")), y: value(block.getInputTargetBlock("Y")),
      width: value(block.getInputTargetBlock("WIDTH")), height: value(block.getInputTargetBlock("HEIGHT")) };
  }
  if (["vision_class_top", "vision_class_top_confidence", "vision_class_matches",
       "vision_class_confidence", "vision_class_top_list"].includes(block.type)) {
    const metrics: Record<string, string> = {
      vision_class_top: "top_label", vision_class_top_confidence: "top_confidence",
      vision_class_matches: "matches", vision_class_confidence: "class_confidence",
      vision_class_top_list: "top_labels",
    };
    return { operation: "vision.classification.metric", metric: block.type === "vision_class_top" ? field("METRIC") : metrics[block.type],
      ...(block.type === "vision_class_top" || block.type === "vision_class_matches" || block.type === "vision_class_confidence"
        ? { target: value(block.getInputTargetBlock("TARGET")) } : {}),
      ...(["vision_class_top", "vision_class_top_list"].includes(block.type) ? { count: value(block.getInputTargetBlock("COUNT")) } : {}) };
  }
  if (block.type === "vision_segment_present" || block.type === "vision_segment_metric" || block.type === "vision_segment_region") {
    return { operation: "vision.segment.metric", class_id: Number(field("CLASS")),
      metric: block.type === "vision_segment_present" ? "present" : field("METRIC"),
      ...(block.type === "vision_segment_region" ? {
        x: value(block.getInputTargetBlock("X")), y: value(block.getInputTargetBlock("Y")),
        width: value(block.getInputTargetBlock("WIDTH")), height: value(block.getInputTargetBlock("HEIGHT")),
      } : {}) };
  }
  if (block.type === "vision_segment_dominant") return { operation: "vision.segment.dominant" };
  if (["vision_pose_count", "vision_pose_point", "vision_pose_angle", "vision_pose_gesture", "vision_pose_movement_count"].includes(block.type)) {
    return { operation: "vision.pose.metric",
      metric: block.type === "vision_pose_count" ? "count" : block.type === "vision_pose_angle" ? "angle"
        : block.type === "vision_pose_gesture" ? "gesture"
        : block.type === "vision_pose_movement_count" ? "movement_count" : field("METRIC"),
      point: block.type === "vision_pose_count" || block.type === "vision_pose_gesture" || block.type === "vision_pose_movement_count" ? 0 : Number(field("POINT")),
      ...(block.type === "vision_pose_angle" ? { point_b: Number(field("POINT_B")), point_c: Number(field("POINT_C")) } : {}),
      ...(block.type === "vision_pose_gesture" || block.type === "vision_pose_movement_count" ? { gesture: field("GESTURE") } : {}) };
  }
  if (["vision_code_text", "vision_code_count", "vision_code_position"].includes(block.type)) {
    return { operation: "vision.code.read", kind: field("KIND"),
      metric: block.type === "vision_code_text" ? field("METRIC") : block.type === "vision_code_count" ? "count" : field("AXIS") };
  }
  if (block.type === "vision_track_metric" || block.type === "vision_track_region") {
    return { operation: "vision.track.metric", label: field("CLASS"), metric: field("METRIC"),
      ...(block.type === "vision_track_region" ? {
        x: value(block.getInputTargetBlock("X")), y: value(block.getInputTargetBlock("Y")),
        width: value(block.getInputTargetBlock("WIDTH")), height: value(block.getInputTargetBlock("HEIGHT")),
      } : {}) };
  }
  if (block.type.startsWith("vision_color_") || block.type.startsWith("vision_line_") ||
      block.type.startsWith("vision_shape_") || block.type.startsWith("vision_motion_")) {
    const algorithm = block.type.split("_")[1];
    const metric = block.type.endsWith("present") ? "present" : block.type.endsWith("offset") ? "offset"
      : block.type.endsWith("intensity") ? field("METRIC") : field("METRIC");
    return { operation: "vision.conventional.metric", algorithm, metric,
      target: algorithm === "color" || algorithm === "shape" ? field("TARGET") : algorithm === "line" ? "90" : "",
      ...(block.type === "vision_color_region" || block.type === "vision_line_region" ? {
        x: value(block.getInputTargetBlock("X")), y: value(block.getInputTargetBlock("Y")),
        width: value(block.getInputTargetBlock("WIDTH")), height: value(block.getInputTargetBlock("HEIGHT")),
      } : {}),
      ...(block.type === "vision_line_region" ? { threshold: value(block.getInputTargetBlock("THRESHOLD")),
        polarity: field("POLARITY") } : {}),
      ...(algorithm === "line" && block.type !== "vision_line_region" ? { x: 0, y: 60, width: 100, height: 40 } : {}) };
  }
  if (block.type === "lists_create_with") {
    return {
      operation: "list.create",
      items: block.inputList
        .filter(input => /^ADD\d+$/.test(input.name))
        .map(input => block.getInputTargetBlock(input.name))
        .filter((target): target is Blockly.Block => target !== null)
        .map(target => value(target)),
    };
  }
  if (block.type === "lists_length") {
    return { operation: "list.length", list: value(block.getInputTargetBlock("VALUE")) };
  }
  if (block.type === "list_get_item") {
    return {
      operation: "list.get",
      index: value(block.getInputTargetBlock("INDEX")),
      list: value(block.getInputTargetBlock("LIST")),
    };
  }
  if (block.type === "list_contains") {
    return {
      operation: "list.contains",
      list: value(block.getInputTargetBlock("LIST")),
      item: value(block.getInputTargetBlock("ITEM")),
    };
  }
  if (block.type === "learning_sound") return comparison(field("LEVEL") === "loud" ? "GTE" : "LT",
    { operation: "native.read", sensor: "microphone_peak" }, 3000);
  if (block.type.startsWith("native_imu_") || block.type === "native_microphone_peak") {
    const sensor = block.type === "native_imu_orientation" ? String(block.getFieldValue("SENSOR")) :
      block.type === "native_imu_acceleration" ? "acceleration_m_s2" :
      block.type === "native_imu_gyroscope" ? "gyroscope_deg_s" : "microphone_peak";
    return { operation: "native.read", sensor, axis: Number(block.getFieldValue("AXIS") ?? 0) };
  }
  if (sensors[block.type]) return {
    operation: "module.read", address: moduleReference(block.getFieldValue("ADDRESS")),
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
    const previousLength = operations.length;
    const input = (name: string) => value(block!.getInputTargetBlock(name));
    const body = (name: string) => sequence(block!.getInputTargetBlock(name), depth + 1);
    switch (block.type) {
      case "ser_data_publish": operations.push({ operation: "data.publish", channel: input("CHANNEL"), value: input("VALUE") }); break;
      case "native_microphone_record_while": operations.push({ operation: "audio.capture_while", condition: input("CONDITION") }); break;
      case "native_microphone_capture": operations.push({ operation: "audio.capture", seconds: input("SECONDS") }); break;
      case "native_speaker_play_recording": operations.push({ operation: "audio.play_recording" }); break;
      case "native_speaker_play": operations.push({ operation: "audio.play", file: String(block.getFieldValue("FILE") ?? ""), loop: block.getFieldValue("LOOP") === "TRUE" }); break;
      case "learning_play_note": operations.push(block.getFieldValue("MODE") === "test" ? { operation: "audio.tone" } : { operation: "audio.note", note: String(block.getFieldValue("NOTE")), seconds: input("SECONDS") }); break;
      case "learning_stop_sound": operations.push({ operation: "audio.stop" }); break;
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
      case "display_show_text": {
        const position = String(block.getFieldValue("POS") || "center") as ShowText["position"];
        operations.push({ operation: "display.show_text", text: input("TEXT"),
          ...(position !== "center" ? { position } : {}) });
        break;
      }
      case "display_show_camera": operations.push({
        operation: block.getFieldValue("ACTION") === "hide" ? "display.hide_camera" : "display.show_camera", overlay: block.getFieldValue("OVERLAY") === "TRUE",
        min_confidence: block.getInputTargetBlock("MIN_CONF") ? input("MIN_CONF") : 50,
      }); break;
      case "display_hide_camera": operations.push({ operation: "display.hide_camera" }); break;
      case "display_clear": operations.push({ operation: "display.clear",
        ...(block.getFieldValue("SCOPE") !== "all" ? { scope: String(block.getFieldValue("SCOPE")), key: String(block.getFieldValue("KEY") ?? "") } : {}) }); break;
      case "display_show_image":
      case "display_play_video": operations.push({ operation: block.type === "display_show_image" ? "display.show_image" : "display.play_video",
        file: String(block.getFieldValue("FILE") ?? ""), loop: block.getFieldValue("LOOP") === "TRUE" }); break;
      case "display_set_position_custom": operations.push({ operation: "display.position", position: "custom", x: input("X"), y: input("Y") }); break;
      case "display_set_position_preset": {
        const positions: Record<string, string> = { superior_esquerdo: "top_left", superior_centro: "top_center", superior_direito: "top_right",
          meio_esquerdo: "middle_left", centro: "center", meio_direito: "middle_right",
          inferior_esquerdo: "bottom_left", inferior_centro: "bottom_center", inferior_direito: "bottom_right" };
        operations.push(block.getFieldValue("POS") === "livre"
          ? { operation: "display.position", position: "custom", x: input("X"), y: input("Y") }
          : { operation: "display.position", position: positions[String(block.getFieldValue("POS"))] }); break;
      }
      case "display_set_size": operations.push({ operation: "display.size", width: input("WIDTH"), height: input("HEIGHT") }); break;
      case "control_wait": operations.push({ operation: "system.wait", seconds: input("DURATION") }); break;
      case "control_stop": operations.push({ operation: "system.stop" }); break;
      case "control_repeat": operations.push({ operation: "control.repeat", times: input("TIMES"), body: body("DO") }); break;
      case "control_forever": operations.push({ operation: "control.forever", body: body("DO") }); break;
      case "controls_forEach": operations.push({
        operation: "control.for_each",
        variable: variableName(block),
        list: input("LIST"),
        body: body("DO"),
      }); break;
      case "control_if":
      case "control_if_else": operations.push({ operation: "control.if", condition: input("COND"),
        body: body("DO"), otherwise: block.type === "control_if_else" ? body("ELSE") : [] }); break;
      case "control_wait_until": operations.push({ operation: "control.wait_until", condition: input("COND") }); break;
      case "learning_mark_heading": operations.push({ operation: "orientation.mark" }); break;
      case "learning_stepper_turn":
      case "learning_stepper_degrees":
        operations.push({ operation: "stepper.turn", address: moduleReference(block.getFieldValue("ADDRESS")),
          value: block.type === "learning_stepper_turn" ? Number(block.getFieldValue("ANGLE")) : input("ANGLE"),
          sense: String(block.getFieldValue("SENSE")),
          steps_per_turn: modulePreferences(Number(block.getFieldValue("ADDRESS"))).stepsPerTurn ?? 4096 });
        break;
      case "learning_servo": {
        const address = moduleReference(block.getFieldValue("ADDRESS"));
        operations.push({ operation: "servo.position", address,
          value: servoPreset(Number(address), String(block.getFieldValue("SIDE"))) });
        break;
      }
      case "module_stepper_run":
        operations.push({ operation:"stepper.run", address:moduleReference(block.getFieldValue("ADDRESS")),
          mode:String(block.getFieldValue("MODE")),direction:Number(block.getFieldValue("DIRECTION")),
          duration:block.getFieldValue("MODE")==="timed" ? input("SECONDS") : 0,
          speed:input("SPEED"),acceleration:input("ACCELERATION") });
        break;
      case "module_stepper_move":
        if (["degrees", "turns"].includes(String(block.getFieldValue("UNIT")))) {
          operations.push({ operation: "stepper.turn", address: moduleReference(block.getFieldValue("ADDRESS")),
            value: block.getFieldValue("UNIT") === "turns" ? { operation: "operator", function: "MULTIPLY", values: [input("VALUE"), 360] } : input("VALUE"), sense: "clockwise",
            steps_per_turn: modulePreferences(Number(block.getFieldValue("ADDRESS"))).stepsPerTurn ?? 4096 });
          break;
        }
        operations.push({ operation: "stepper.move", address: moduleReference(block.getFieldValue("ADDRESS")),
          value: input("VALUE") });
        break;
      case "module_stepper_stop":
      case "module_servo_position": {
        const actions: Record<string, string> = { module_stepper_stop: "stepper.stop", module_servo_position: "servo.position" };
        operations.push({ operation: actions[block.type], address: moduleReference(block.getFieldValue("ADDRESS")),
          value: block.type === "module_stepper_stop" ? 0 : block.getFieldValue("MODE") === "preset"
            ? servoPreset(Number(block.getFieldValue("ADDRESS")), String(block.getFieldValue("SIDE"))) : input("VALUE") });
        break;
      }
      default: throw Error(`Bloco ainda não executável: ${block.type}`);
    }
    if (operations.length > previousLength) {
      operations[operations.length - 1] = { ...operations[operations.length - 1], block_id: block.id };
    }
    block = block.getNextBlock();
  }
  return operations;
}

const CONDITION_EVENT_TYPES = new Set([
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
]);

function eventCondition(block: Blockly.Block): Value {
  const field = (name: string) => String(block.getFieldValue(name));
  if (block.type === "event_when_light") {
    return {
      operation: "operator",
      function: field("LEVEL") === "bright" ? "GTE" : "LT",
      values: [
        { operation: "module.read", address: moduleReference(field("ADDRESS")), sensor: "light_percent" },
        value(block.getInputTargetBlock("LIMIT")),
      ],
    };
  }
  if (block.type === "event_when_temperature" || block.type === "event_when_humidity") {
    return {
      operation: "operator",
      function: field("COMPARE") === "above" ? "GT" : "LT",
      values: [
        {
          operation: "module.read",
          address: moduleReference(field("ADDRESS")),
          sensor: block.type === "event_when_temperature" ? "temperature_c" : "humidity_percent",
        },
        value(block.getInputTargetBlock("LIMIT")),
      ],
    };
  }
  if (block.type === "event_when_tilted" || block.type === "event_when_turning") {
    return {
      operation: block.type === "event_when_tilted" ? "orientation.tilted" : "orientation.turning",
      side: field("SIDE"),
    };
  }
  if (block.type === "event_when_classified") {
    return { operation: "vision.classification.metric", metric: "matches",
      target: value(block.getInputTargetBlock("TARGET")) };
  }
  if (block.type === "event_when_segment_area") {
    return { operation: "operator", function: "GT", values: [
      { operation: "vision.segment.metric", class_id: Number(field("CLASS")), metric: "area_percent" },
      value(block.getInputTargetBlock("LIMIT")),
    ] };
  }
  if (block.type === "event_when_pose") {
    return { operation: "operator", function: "GT", values: [
      { operation: "vision.pose.metric", metric: "count", point: 0 }, 0] };
  }
  if (block.type === "event_when_gesture") {
    return { operation: "vision.pose.metric", metric: "gesture", gesture: field("GESTURE") };
  }
  if (block.type === "event_when_track_region") {
    return { operation: "vision.track.metric", label: field("CLASS"), metric: field("METRIC"),
      x: value(block.getInputTargetBlock("X")), y: value(block.getInputTargetBlock("Y")),
      width: value(block.getInputTargetBlock("WIDTH")), height: value(block.getInputTargetBlock("HEIGHT")) };
  }
  if (block.type === "event_when_color" || block.type === "event_when_motion") {
    return { operation: "vision.conventional.metric", algorithm: block.type === "event_when_color" ? "color" : "motion",
      metric: "present", target: block.type === "event_when_color" ? field("TARGET") : "" };
  }
  return { operation: "camera.sees", label: field("CLASS") };
}

export type SerProgram = ProgramV1;
export function serProgram(json: Record<string, unknown>, visionMode?: VisionMode): SerProgram {
  const workspace = new Blockly.Workspace();
  try {
    const migrated = migrateMediaWorkspace(json);
    rememberAssetNames(migrated);
    const analysis = analyzeWorkspaceVision(migrated, visionMode ?? "conventional");
    if (analysis.requiredModes.length > 1) {
      throw Error("O programa combina blocos de modos de visão incompatíveis.");
    }
    if (visionMode && analysis.incompatibleTypes.length > 0) {
      const required = analysis.requiredModes[0];
      throw Error(`Os blocos de visão usados exigem o modo "${visionModeLabel(required)}" (atual: "${visionModeLabel(visionMode)}").`);
    }
    const resolvedVisionMode = analysis.usesVision
      ? (visionMode ?? analysis.requiredModes[0] ?? "conventional")
      : null;
    Blockly.serialization.workspaces.load(migrated, workspace);
    const topBlocks = workspace.getTopBlocks(true);
    const starts = topBlocks.filter(block => block.type === "event_when_program_starts");
    const timers = topBlocks.filter(block => block.type === "event_when_timer_greater_than");
    const listeners = topBlocks.filter(block => block.type.startsWith("event_") &&
      !["event_when_program_starts", "event_when_timer_greater_than"].includes(block.type));
    if (!starts.length && !timers.length && !listeners.length) throw Error("Configure um evento para iniciar o programa.");
    const procedures = topBlocks.filter(block => ["procedures_defnoreturn", "procedures_defreturn"].includes(block.type))
      .map(block => {
        const info = (block as ProcedureBlock).getProcedureDef?.();
        if (!info) throw Error("Definição de procedimento inválida.");
        const result = block.getInputTargetBlock("RETURN");
        return { name: info[0], block_id: block.id, parameters: info[1], returns: info[2],
          body: sequence(block.getInputTargetBlock("STACK")), return_value: result ? value(result) : null };
      });
    const variables = workspace.getVariableMap().getAllVariables().map(variable => variable.getName());
    const used = usedResources(migrated);
    const declared = resourcesOf(migrated).filter(resource => used.has(resource.id));
    const shared = { version: 1, ...(declared.length ? { module_resources: declared, module_mapping_key: mappingKeyOf(migrated) || undefined } : {}), ...(variables.length ? { variables } : {}),
      ...(procedures.length ? { procedures } : {}),
      ...(resolvedVisionMode ? { vision: { mode: resolvedVisionMode } } : {}) };
    if (starts.length === 1 && !timers.length && !listeners.length) return { ...shared, operations: sequence(starts[0].getNextBlock()) } as SerProgram;
    return { ...shared, events: [
      ...starts.map(block => ({ event: "start", block_id: block.id, body: sequence(block.getNextBlock()) })),
      ...timers.map(block => ({ event: "timer", block_id: block.id, seconds: value(block.getInputTargetBlock("VALUE")),
        body: sequence(block.getInputTargetBlock("DO")) })),
      ...listeners.map(eventProgram),
    ] } as SerProgram;
  } finally { workspace.dispose(); }
}

function eventProgram(block: Blockly.Block) {
  const type = block.type;
  const field = (name: string) => String(block.getFieldValue(name) ?? "");
  const input = (name: string, fallback: Value = 0) => block.getInputTargetBlock(name) ? value(block.getInputTargetBlock(name)) : fallback;
  const body = sequence(block.getInputTargetBlock("DO"));
  const common = { block_id: block.id, body,
    interval: Number(block.getFieldValue("SAMPLE_INTERVAL") ?? .1),
    stable_seconds: Number(block.getFieldValue("STABLE_SECONDS") ?? .05),
    hysteresis: Number(block.getFieldValue("HYSTERESIS") ?? 0) };
  const transition = field("TRANSITION") || "rising";
  if (type === "event_every_interval") return { ...common, event: "periodic", interval: numericInput(block, "INTERVAL", 1), initial: block.getFieldValue("INITIAL") !== "FALSE" };
  if (type === "event_when_ir_pair_changed") return { ...common, event: "change", initial: true, condition: {
    operation: "event.source", resource: "ir_pair", address: moduleReference(field("LEFT")), right_address: moduleReference(field("RIGHT")) } };
  if (type.startsWith("event_when_imu_") && type.endsWith("_changed")) {
    const name = type.replace("event_when_imu_", "").replace("_changed", "");
    const sensor = name === "orientation" ? Number(field("AXIS")) === 1 ? "pitch_deg" : "roll_deg"
      : name === "acceleration" ? "acceleration_m_s2" : "gyroscope_deg_s";
    return { ...common, event: "change", tolerance: numericInput(block, "DELTA", 1), initial: true,
      condition: { operation: "native.read", sensor, axis: Number(field("AXIS")) } };
  }
  if (type === "event_when_ser_data_received" || type.endsWith("_state")) {
    const resource = type === "event_when_ser_data_received" ? "data" : type.replace("event_when_", "").replace("_state", "");
    const availability = ["available", "unavailable", "ready"].includes(field("STATE"));
    return { ...common, event: availability ? "condition" : "change", initial: availability, stable_seconds: availability ? common.stable_seconds : 0,
      condition: { operation: "event.source", resource, address: moduleReference(field("ADDRESS")) || 0,
        state: field("STATE"), channel: type === "event_when_ser_data_received" ? textInput(block, "CHANNEL", "entrada") : "" } };
  }
  if (type === "event_when_tracking_changed") return { ...common, event: "change", tolerance: numericInput(block, "DELTA", 1),
    condition: { operation: "vision.track.metric", label: field("CLASS"), metric: field("METRIC") } };
  if (type === "event_when_code_read") return { ...common, event: "change", condition: { operation: "vision.code.read", kind: field("KIND"), metric: "text" } };
  if (["event_when_line", "event_when_shape"].includes(type)) return { ...common, event: "condition", transition: "change",
    condition: { operation: "vision.conventional.metric", algorithm: type.endsWith("line") ? "line" : "shape", metric: "present", target: field("TARGET"), ...(type.endsWith("line") ? { polarity: field("TARGET") } : {}) } };
  if (type === "event_when_ir_detected") return { ...common, event: "detect", transition,
    sensor: { operation: "module.read", address: moduleReference(field("ADDRESS")), sensor: "infrared", channel: 0 } };
  if (type === "event_when_loud_sound") return { ...common, event: "sound" };
  if (CONDITION_EVENT_TYPES.has(type)) {
    if (["event_when_temperature", "event_when_humidity", "event_when_light"].includes(type) &&
        (field("COMPARE") === "change" || field("LEVEL") === "change")) {
      return { ...common, event: "change", initial: true, tolerance: numericInput(block, "LIMIT", 1), condition: {
        operation: "module.read", address: moduleReference(field("ADDRESS")), sensor: type.includes("temperature") ? "temperature_c" : type.includes("humidity") ? "humidity_percent" : "light_percent" } };
    }
    return { ...common, event: "condition", transition, condition: eventCondition(block) };
  }
  throw Error(`Evento ainda não executável: ${type}`);
}

function numericInput(block: Blockly.Block, name: string, fallback: number) {
  const target = block.getInputTargetBlock(name);
  if (!target) return fallback;
  if (target.type !== "math_number") throw Error(`O parâmetro ${name} do evento deve ser um número constante.`);
  return Number(target.getFieldValue("NUM"));
}
function textInput(block: Blockly.Block, name: string, fallback: string) {
  const target = block.getInputTargetBlock(name);
  if (!target) return fallback;
  if (target.type !== "text") throw Error(`O canal do evento deve ser um texto constante.`);
  return String(target.getFieldValue("TEXT"));
}
