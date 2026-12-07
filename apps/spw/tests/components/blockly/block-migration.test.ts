import { expect, it } from "vitest";
import { migrateMediaWorkspace } from "../../../src/components/blockly/migrate-media-workspace";
import { catalog } from "../../../src/components/blockly/block-catalog";

const destinations: Record<string, string> = {
  learning_camera_sees: "vision_object_sees", learning_camera_count: "vision_object_count",
  vision_object_position: "vision_object_confidence", vision_object_area: "vision_object_confidence",
  vision_class_top_confidence: "vision_class_top", vision_class_confidence: "vision_class_top", vision_class_top_list: "vision_class_top",
  vision_segment_present: "vision_segment_region", vision_segment_metric: "vision_segment_region",
  vision_code_count: "vision_code_text", vision_code_position: "vision_code_text",
  vision_color_present: "vision_color_region", vision_color_metric: "vision_color_region",
  vision_line_present: "vision_line_region", vision_line_offset: "vision_line_region",
  vision_shape_present: "vision_shape_metric", vision_motion_present: "vision_motion_intensity",
  learning_stepper_turn: "module_stepper_move", learning_stepper_degrees: "module_stepper_move",
  learning_servo: "module_servo_position", native_speaker_tone: "learning_play_note",
  display_hide_camera: "display_show_camera", display_set_position_custom: "display_set_position_preset",
};
it("maps every retired ID and preserves identity, comments and layout", () => {
  expect(Object.keys(destinations).sort()).toEqual(catalog.blocks.filter(b => b.legacy).map(b => b.type).sort());
  for (const [type, target] of Object.entries(destinations)) {
    const before = { type, id: "saved-id", x: 80, y: 40, fields: { ADDRESS: "16" }, icons: { comment: { text: "saved" } } };
    const after = migrateMediaWorkspace(before);
    expect(after).toMatchObject({ type: target, id: "saved-id", x: 80, y: 40, icons: before.icons });
    expect(before.type).toBe(type);
    expect(migrateMediaWorkspace(after)).toEqual(after);
  }
});
it("preserves a dynamic object expression and nested input identity", () => {
  const expression = { block: { type: "variables_get", id: "expression-id", fields: { VAR: { id: "variable-id" } } } };
  const migrated = migrateMediaWorkspace({ type: "learning_camera_sees", inputs: { OBJECT: expression } });
  expect(migrated).toMatchObject({ type: "vision_object_sees", fields: { LABEL_MODE: "expression" }, inputs: { OBJECT: expression } });
});
it("preserves signed dynamic stepper angles and multiplies the direction once", () => {
  const expression = { block: { type: "variables_get", id: "angle", fields: { VAR: { id: "v" } } } };
  const migrated = migrateMediaWorkspace({ type: "learning_stepper_degrees", fields: { ADDRESS: "16", SENSE: "counterclockwise" }, inputs: { ANGLE: expression } });
  expect(migrated).toMatchObject({ type: "module_stepper_move", fields: { ADDRESS: "16", UNIT: "degrees" }, inputs: {
    VALUE: { block: { type: "math_arithmetic", fields: { OP: "MULTIPLY" }, inputs: { A: expression, B: { shadow: { fields: { NUM: -1 } } } } } },
  } });
});
it("keeps the legacy line ROI and threshold instead of expanding it to the whole image", () => {
  expect(migrateMediaWorkspace({ type: "vision_line_present" })).toMatchObject({ type: "vision_line_region", fields: { METRIC: "present", POLARITY: "dark" }, inputs: {
    Y: { shadow: { fields: { NUM: 60 } } }, HEIGHT: { shadow: { fields: { NUM: 40 } } }, THRESHOLD: { shadow: { fields: { NUM: 90 } } },
  } });
});
