import { catalog } from "./block-catalog";

const categoryCss = (name: string) => ({
  row: `spw-toolbox-row spw-toolbox-${name}`,
  label: "spw-toolbox-label",
  icon: "spw-toolbox-icon",
});

const displayShadowInputs: Record<
  string,
  Record<string, { shadow: { type: string; fields: Record<string, unknown> } }>
> = {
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
  native_speaker_play: { FILE: { shadow: { type: "text", fields: { TEXT: "audio.wav" } } } },
  display_show_image: {
    FILE: { shadow: { type: "text", fields: { TEXT: "imagem.png" } } },
  },
  display_play_video: {
    FILE: { shadow: { type: "text", fields: { TEXT: "video.mp4" } } },
  },
  display_set_position_custom: {
    X: { shadow: { type: "math_number", fields: { NUM: 100 } } },
    Y: { shadow: { type: "math_number", fields: { NUM: 50 } } },
  },
  display_set_size: {
    WIDTH: { shadow: { type: "math_number", fields: { NUM: 200 } } },
    HEIGHT: { shadow: { type: "math_number", fields: { NUM: 200 } } },
  },
};

function catalogCategoryToToolbox(cat: (typeof catalog.categories)[number]) {
  const blocksForCategory = catalog.blocks
    .filter((b) => b.category === cat.id)
    .map((b) => ({
      kind: "block" as const,
      type: b.type,
      ...(displayShadowInputs[b.type] ? { inputs: displayShadowInputs[b.type] } : {}),
    }));

  return {
    kind: "category" as const,
    name: cat.name,
    colour: cat.colour,
    cssConfig: categoryCss(cat.id),
    contents: blocksForCategory,
  };
}

export const toolbox = {
  kind: "categoryToolbox",
  contents: [
    ...catalog.categories
      .filter(
        (c) =>
          c.id === "display" ||
          c.id === "sensors" ||
          c.id === "events" ||
          c.id === "control" || c.id === "ser_data",
      )
      .map(catalogCategoryToToolbox),
    {
      kind: "category",
      name: "Operadores",
      colour: "#4CAF50",
      cssConfig: categoryCss("operadores"),
      contents: [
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
      name: "Variaveis",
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
