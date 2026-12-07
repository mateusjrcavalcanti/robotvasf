import { catalog } from "./block-catalog";
import { requiredModeForCapability, type VisionMode } from "../../lib/vision";

const categoryCss = (name: string) => ({
  row: `spw-toolbox-row spw-toolbox-${name}`,
  label: "spw-toolbox-label",
  icon: "spw-toolbox-icon",
});

const displayShadowInputs: Record<
  string,
  Record<string, { shadow: { type: string; fields: Record<string, unknown> } }>
> = {
  vision_class_top: { TARGET: { shadow: { type: "text", fields: { TEXT: "" } } }, COUNT: { shadow: { type: "math_number", fields: { NUM: 5 } } } },
  display_set_position_preset: { X: { shadow: { type: "math_number", fields: { NUM: 0 } } }, Y: { shadow: { type: "math_number", fields: { NUM: 0 } } } },
  event_every_interval: { INTERVAL: { shadow: { type: "math_number", fields: { NUM: 1 } } } },
  event_when_ser_data_received: { CHANNEL: { shadow: { type: "text", fields: { TEXT: "entrada" } } } },
  event_when_light: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 50 } } } },
  event_when_temperature: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 28 } } } },
  event_when_humidity: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 60 } } } },
  vision_object_list: { MIN_CONF: { shadow: { type: "math_number", fields: { NUM: 50 } } } },
  vision_classify_region: {
    X: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 20 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 50 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 60 } } },
  },
  vision_track_region: {
    X: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 50 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 50 } } },
  },
  event_when_track_region: {
    X: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 50 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 50 } } },
  },
  vision_color_region: {
    X: { shadow: { type: "math_number", fields: { NUM: 0 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 0 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 100 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 100 } } },
  },
  vision_line_region: {
    THRESHOLD: { shadow: { type: "math_number", fields: { NUM: 90 } } },
    X: { shadow: { type: "math_number", fields: { NUM: 0 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 60 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 100 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 40 } } },
  },
  vision_segment_region: {
    X: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 25 } } },
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 50 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 50 } } },
  },
  vision_class_matches: { TARGET: { shadow: { type: "text", fields: { TEXT: "Egyptian cat" } } } },
  vision_class_confidence: { TARGET: { shadow: { type: "text", fields: { TEXT: "Egyptian cat" } } } },
  vision_class_top_list: { COUNT: { shadow: { type: "math_number", fields: { NUM: 5 } } } },
  event_when_classified: { TARGET: { shadow: { type: "text", fields: { TEXT: "Egyptian cat" } } } },
  event_when_segment_area: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 20 } } } },
  display_show_camera: { MIN_CONF: { shadow: { type: "math_number", fields: { NUM: 80 } } } },
  list_get_item: { INDEX: { shadow: { type: "math_number", fields: { NUM: 1 } } } },
  list_contains: { ITEM: { shadow: { type: "text", fields: { TEXT: "pessoa" } } } },
  learning_play_note: { SECONDS: { shadow: { type: "math_number", fields: { NUM: 0.5 } } } },
  learning_light: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 50 } } } },
  learning_temperature: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 28 } } } },
  learning_humidity: { LIMIT: { shadow: { type: "math_number", fields: { NUM: 60 } } } },
  learning_stepper_degrees: { ANGLE: { shadow: { type: "math_number", fields: { NUM: 90 } } } },
  module_stepper_run: { SECONDS: { shadow: { type: "math_number", fields: { NUM: 2 } } }, SPEED: { shadow: { type: "math_number", fields: { NUM: 250 } } }, ACCELERATION: { shadow: { type: "math_number", fields: { NUM: 500 } } } },
  module_stepper_move: { VALUE: { shadow: { type: "math_number", fields: { NUM: 32 } } } },
  module_servo_position: { VALUE: { shadow: { type: "math_number", fields: { NUM: 90 } } } },
  ser_data_read: {
    CHANNEL: { shadow: { type: "text", fields: { TEXT: "entrada" } } },
    DEFAULT: { shadow: { type: "math_number", fields: { NUM: 0 } } },
  },
  ser_data_publish: {
    CHANNEL: { shadow: { type: "text", fields: { TEXT: "saida" } } },
    VALUE: { shadow: { type: "math_number", fields: { NUM: 0 } } },
  },
  display_show_text: {
    TEXT: { shadow: { type: "text", fields: { TEXT: "Olá Robozinho!" } } },
  },
  native_microphone_capture: { SECONDS: { shadow: { type: "math_number", fields: { NUM: 2 } } } },
  display_set_position_custom: {
    X: { shadow: { type: "math_number", fields: { NUM: 100 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 50 } } },
  },
  display_set_size: {
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 200 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 200 } } },
  },
};

function catalogCategoryToToolbox(cat: (typeof catalog.categories)[number], visionMode: VisionMode) {
  const blocksForCategory = catalog.blocks
    .filter((b) => {
      if (b.category !== cat.id || b.legacy) return false;
      if (!b.visionCapability) return true;
      const required = requiredModeForCapability(b.visionCapability);
      return required === null || required === visionMode;
    })
    .map((b) => ({
      kind: "block" as const,
      type: b.type,
      ...(displayShadowInputs[b.type] ? { inputs: displayShadowInputs[b.type] } : {}),
    }));

  const extraBlocks =
    cat.id === "ser_data"
      ? [
          { kind: "block" as const, type: "lists_create_with" },
          { kind: "block" as const, type: "lists_length" },
          { kind: "block" as const, type: "controls_forEach" },
        ]
      : [];

  return {
    kind: "category" as const,
    name: cat.name,
    colour: cat.colour,
    cssConfig: categoryCss(cat.id),
    contents: [...extraBlocks, ...blocksForCategory],
  };
}

export function buildToolbox(visionMode: VisionMode = "objects") {
  return {
    kind: "categoryToolbox",
    contents: [
      ...catalog.categories
        .map((c) => catalogCategoryToToolbox(c, visionMode)),
      {
        kind: "category",
        name: "Operadores",
        colour: "#4C9A40",
        cssConfig: categoryCss("operadores"),
        contents: [
          { kind: "block", type: "operator_is_between" },
          { kind: "block", type: "math_number" },
          { kind: "block", type: "math_random_int" },
          { kind: "block", type: "math_arithmetic" },
          { kind: "block", type: "logic_boolean" },
          { kind: "block", type: "logic_compare" },
          { kind: "block", type: "logic_operation" },
          { kind: "block", type: "logic_negate" },
          { kind: "block", type: "logic_ternary" },
          { kind: "block", type: "math_single" },
          { kind: "block", type: "math_round" },
          { kind: "block", type: "math_modulo" },
          { kind: "block", type: "math_constrain" },
          { kind: "block", type: "text" },
          { kind: "block", type: "text_join" },
        ],
      },
      {
        kind: "category",
        name: "Variáveis",
        colour: "#FF5722",
        cssConfig: categoryCss("variaveis"),
        custom: "VARIABLE",
      },
      {
        kind: "category",
        name: "Meus Blocos",
        colour: "#F44336",
        cssConfig: categoryCss("meus-blocos"),
        custom: "PROCEDURE",
      },
    ],
  };
}

export const toolbox = buildToolbox("objects");
