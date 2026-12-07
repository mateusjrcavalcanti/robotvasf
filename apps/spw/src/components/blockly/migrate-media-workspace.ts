import { migrateBlock } from "./migrate-block-workspace";
const mediaBlocks = new Set(["display_show_image", "display_play_video", "native_speaker_play"]);

/** Preserva a escolha feita nos projetos que usavam um bloco de texto em FILE. */
export function migrateMediaWorkspace<T extends Record<string, unknown>>(source: T): T {
  const workspace = structuredClone(source);
  function visit(value: unknown) {
    if (!value || typeof value !== "object") return;
    const item = value as Record<string, unknown>;
    migrateBlock(item);
    const defaults: Record<string, Record<string, number | string>> = {
      vision_class_top: { TARGET: "", COUNT: 5 },
      display_set_position_preset: { X: 0, Y: 0 },
    };
    const required = defaults[String(item.type)];
    if (required) {
      const inputs = (item.inputs ??= {}) as Record<string, unknown>;
      for (const [name, initial] of Object.entries(required)) {
        inputs[name] ??= { shadow: { type: typeof initial === "number" ? "math_number" : "text",
          fields: typeof initial === "number" ? { NUM: initial } : { TEXT: initial } } };
      }
    }
    if (mediaBlocks.has(String(item.type))) {
      const inputs = item.inputs as Record<string, unknown> | undefined;
      const file = inputs?.FILE as Record<string, unknown> | undefined;
      const block = (file?.block ?? file?.shadow) as Record<string, unknown> | undefined;
      const fields = block?.fields as Record<string, unknown> | undefined;
      if (file) {
        const name = block?.type === "text" && typeof fields?.TEXT === "string" ? fields.TEXT : "Selecione um arquivo";
        item.fields = { ...(item.fields as Record<string, unknown> | undefined), FILE: name };
        delete inputs?.FILE;
      }
    }
    Object.values(item).forEach(visit);
  }
  visit(workspace);
  return workspace;
}
