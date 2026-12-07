type Node = Record<string, unknown>;
const number = (amount: number) => ({ shadow: { type: "math_number", fields: { NUM: amount } } });

/** Convert legacy types without discarding IDs, connected expressions or coordinates. */
export function migrateBlock(item: Node) {
  const type = String(item.type ?? "");
  const fields = (item.fields ?? {}) as Node;
  const inputs = (item.inputs ?? {}) as Record<string, unknown>;
  const change = (target: string, additions: Node = {}) => {
    item.type = target;
    item.fields = Object.assign(fields, additions);
    item.inputs = inputs;
  };
  const region = (target: string, metric?: string, bottom = false) => {
    change(target, metric ? { METRIC: metric } : {});
    Object.assign(inputs, { X: number(0), Y: number(bottom ? 60 : 0), WIDTH: number(100), HEIGHT: number(bottom ? 40 : 100) });
  };
  switch (type) {
    case "learning_camera_sees": case "learning_camera_count":
      change(type.endsWith("sees") ? "vision_object_sees" : "vision_object_count", { LABEL_MODE: "expression" }); break;
    case "vision_object_position": change("vision_object_confidence", { METRIC: fields.AXIS ?? "x" }); delete fields.AXIS; break;
    case "vision_object_area": change("vision_object_confidence", { METRIC: "area" }); break;
    case "vision_class_top_confidence": change("vision_class_top", { METRIC: "top_confidence" }); break;
    case "vision_class_confidence": change("vision_class_top", { METRIC: "class_confidence" }); break;
    case "vision_class_top_list": change("vision_class_top", { METRIC: "top_labels" }); break;
    case "vision_segment_present": region("vision_segment_region", "present"); break;
    case "vision_segment_metric": region("vision_segment_region"); break;
    case "vision_code_count": change("vision_code_text", { METRIC: "count" }); break;
    case "vision_code_position": change("vision_code_text", { METRIC: fields.AXIS ?? "x" }); delete fields.AXIS; break;
    case "vision_color_present": region("vision_color_region", "present"); break;
    case "vision_color_metric": region("vision_color_region"); break;
    case "vision_line_present": case "vision_line_offset":
      region("vision_line_region", type.endsWith("present") ? "present" : "offset", true);
      fields.POLARITY = "dark"; inputs.THRESHOLD = number(90); break;
    case "vision_shape_present": change("vision_shape_metric", { METRIC: "present" }); break;
    case "vision_motion_present": change("vision_motion_intensity", { METRIC: "present" }); break;
    case "learning_stepper_turn": case "learning_stepper_degrees": {
      let angle = inputs.ANGLE ?? number(Number(fields.ANGLE ?? 90));
      if (fields.SENSE === "counterclockwise") {
        angle = { block: { type: "math_arithmetic", fields: { OP: "MULTIPLY" }, inputs: { A: angle, B: number(-1) } } };
      }
      inputs.VALUE = angle; delete inputs.ANGLE;
      change("module_stepper_move", { UNIT: "degrees" }); delete fields.ANGLE; delete fields.SENSE; break;
    }
    case "learning_servo": change("module_servo_position", { MODE: "preset" }); inputs.VALUE = number(90); break;
    case "native_speaker_tone": change("learning_play_note", { MODE: "test" }); inputs.SECONDS = number(1); break;
    case "display_hide_camera": change("display_show_camera", { ACTION: "hide", OVERLAY: false }); inputs.MIN_CONF = number(50); break;
    case "display_set_position_custom": change("display_set_position_preset", { POS: "livre" }); break;
  }
}
