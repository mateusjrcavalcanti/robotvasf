import * as Blockly from "blockly/core";
import { catalog } from "./block-catalog";

/** Longer groups use separate rows; inactive mode inputs keep their connections. */
export const advancedInputs: Record<string, string[]> = {
  vision_color_region: ["X", "Y", "WIDTH", "HEIGHT"],
  vision_line_region: ["THRESHOLD", "X", "Y", "WIDTH", "HEIGHT"],
  vision_segment_region: ["X", "Y", "WIDTH", "HEIGHT"],
  vision_track_region: ["X", "Y", "WIDTH", "HEIGHT"],
  event_when_track_region: ["X", "Y", "WIDTH", "HEIGHT"],
  vision_classify_region: ["X", "Y", "WIDTH", "HEIGHT"],
};

/** Only the closed field is abbreviated; menu labels, values and tooltips stay full. */
function compactDropdowns(block: Blockly.Block) {
  for (const input of block.inputList) for (const field of input.fieldRow) {
    if (field instanceof Blockly.FieldTextInput) {
      field.maxDisplayLength = 24;
      field.setTooltip(() => String(field.getValue() ?? ""));
    }
    if (!(field instanceof Blockly.FieldDropdown)) continue;
    const hook = field as unknown as { getText_: () => string | null };
    const original = hook.getText_.bind(field);
    const fullText = () => {
      const option = field.getOptions(true).find(option => Array.isArray(option) && option[1] === field.getValue());
      return Array.isArray(option) && typeof option[0] === "string" ? option[0] : original();
    };
    hook.getText_ = () => {
      const full = fullText();
      if (!full) return full;
      const characters = [...full];
      if (characters.length > 24 && full.endsWith("— indisponível")) return [...full.split(" — ")[0]].slice(0, 13).join("") + "… · ausente";
      return characters.length > 24 ? characters.slice(0, 23).join("") + "…" : full;
    };
    field.setTooltip(() => fullText() ?? "");
  }
}

export function installExpansion(block: Blockly.Block) {
  const type = block.type;
  const advanced = new Set<Blockly.Input>();
  const rowOf = (name: string) => {
    const field = block.getField(name);
    return field ? block.inputList.find(input => input.fieldRow.includes(field)) : undefined;
  };
  const addAdvanced = (input?: Blockly.Input | null) => { if (input) advanced.add(input); };
  for (const name of advancedInputs[type] ?? []) addAdvanced(block.getInput(name));
  const sensorQuery = type !== "vision_imagenet_class" && block.outputConnection &&
    (type.startsWith("vision_") || type.startsWith("module_") || type.startsWith("native_imu"));
  if (["vision_object_sees", "vision_object_count"].includes(type)) addAdvanced(rowOf("LABEL_MODE"));
  if (sensorQuery) {
    const source = new Blockly.FieldDropdown([["atual", "current"], ["deste evento", "event"]]);
    if (advanced.size === 0) {
      // A single short setting replaces the toggle, on the existing header row.
      block.inputList[0].appendField("Leitura").appendField(source, "SAMPLE_SOURCE");
    } else {
      addAdvanced(block.appendDummyInput("SAMPLE_SOURCE").appendField("Leitura")
        .appendField(source, "SAMPLE_SOURCE"));
    }
  }
  if (type === "display_show_camera") {
    addAdvanced(rowOf("OVERLAY"));
    addAdvanced(block.getInput("MIN_CONF"));
  }
  const eventOptions = type.startsWith("event_") && !["event_when_program_starts", "event_when_timer_greater_than"].includes(type);
  if (type === "event_every_interval") {
    addAdvanced(block.appendDummyInput("INITIAL").appendField("Executar no início")
      .appendField(new Blockly.FieldCheckbox("TRUE"), "INITIAL"));
  }
  if (eventOptions) {
    addAdvanced(block.appendDummyInput("EVENT_OPTIONS").appendField("Estabilidade (s)")
      .appendField(new Blockly.FieldNumber(.05, 0, 60), "STABLE_SECONDS"));
    addAdvanced(block.appendDummyInput("EVENT_RATE").appendField("Intervalo (s)")
      .appendField(new Blockly.FieldNumber(.1, .05, 86400), "SAMPLE_INTERVAL"));
    const trigger = catalog.blocks.find(definition => definition.type === type)?.args.find(arg => arg.name === "TRANSITION");
    if (!block.getField("TRANSITION") && (trigger?.kind === "dropdown" || type === "event_when_vision_object")) {
      block.appendDummyInput("EVENT_TRANSITION").appendField("Disparar ao")
        .appendField(new Blockly.FieldDropdown(trigger?.kind === "dropdown" ? trigger.options :
          [["começar a detectar", "rising"], ["deixar de detectar", "falling"], ["mudar a detecção", "change"]]), "TRANSITION");
    }
    addAdvanced(rowOf("TRANSITION"));
  }
  if (["event_when_temperature", "event_when_humidity", "event_when_light", "event_when_segment_area"].includes(type)) {
    addAdvanced(block.appendDummyInput("EVENT_HYSTERESIS").appendField("Histerese")
      .appendField(new Blockly.FieldNumber(0, 0, 1000), "HYSTERESIS"));
  }

  const apply = (overrides: Record<string, unknown> = {}) => {
    const field = (name: string) => String(overrides[name] ?? block.getFieldValue(name) ?? "");
    let changed = false;
    const visible = (input: Blockly.Input | undefined | null, show: boolean) => {
      if (input && input.isVisible() !== show) { input.setVisible(show); changed = true; }
    };
    if (["event_when_temperature", "event_when_humidity", "event_when_light"].includes(type)) {
      const thresholdMode = field(type === "event_when_light" ? "LEVEL" : "COMPARE") !== "change";
      visible(rowOf("TRANSITION"), thresholdMode);
      visible(rowOf("HYSTERESIS"), thresholdMode);
    }
    if (type === "module_stepper_run") visible(block.getInput("SECONDS"), field("MODE") === "timed");
    if (type === "module_servo_position") {
      visible(block.getInput("VALUE"), field("MODE") !== "preset");
      visible(rowOf("SIDE"), field("MODE") === "preset");
    }
    if (type === "vision_class_top") {
      visible(block.getInput("TARGET"), field("METRIC") === "class_confidence");
      visible(block.getInput("COUNT"), field("METRIC") === "top_labels");
    }
    if (type === "display_set_position_preset") {
      visible(block.getInput("X"), field("POS") === "livre");
      visible(block.getInput("Y"), field("POS") === "livre");
    }
    if (type === "display_show_camera") {
      const showing = field("ACTION") !== "hide";
      visible(rowOf("OVERLAY"), showing);
      visible(block.getInput("MIN_CONF"), showing && field("OVERLAY") === "TRUE");
    }
    if (["vision_object_sees", "vision_object_count"].includes(type)) {
      const expression = field("LABEL_MODE") === "expression";
      const classField = block.getField("CLASS");
      if (classField && classField.isVisible() === expression) { classField.setVisible(!expression); changed = true; }
      visible(block.getInput("OBJECT"), expression);
    }
    if (type === "module_infrared") {
      const hasChannelChoice = ["1", "2"].includes(field("ADDRESS")) || field("CHANNEL") === "1";
      visible(rowOf("CHANNEL"), hasChannelChoice);
    }
    // Let Blockly render children before parents after visibility changes during loading.
    // Rendering synchronously here can leave connected reporters without SVG geometry.
    if (changed && block.rendered) void Blockly.renderManagement.queueRender(block as Blockly.BlockSvg);
  };
  // Ignore the obsolete expansion flag in saved projects; settings are always visible.
  if (advanced.size || sensorQuery) block.loadExtraState = () => {};
  for (const name of ["MODE", "METRIC", "ACTION", "POS", "LABEL_MODE", "SAMPLE_SOURCE", "TRANSITION", "OVERLAY", "ADDRESS", "COMPARE", "LEVEL"]) {
    block.getField(name)?.setValidator(value => { apply({ [name]: value }); return value; });
  }
  // Appended dummy inputs form option rows without forcing every value onto its own line.
  compactDropdowns(block);
  if (type === "module_stepper_run") block.setTooltip("Inicia o movimento e segue para o próximo bloco. O executor renova a autorização enquanto o programa está ativo; Parar ou encerrar o programa desliga o motor. Velocidade em meios-passos/s; aceleração em meios-passos/s².");
  else if (type === "module_stepper_read") block.setTooltip("Posição é a contagem de meios-passos comandados desde o boot, não uma medição por encoder. Estado/ocupado são informados pelo controlador.");
  else if (type === "event_when_stepper_state") block.setTooltip("Iniciado confirma a aceitação do comando. Concluído vale para quantidade/tempo; contínuo termina por parada. Sem encoder, não comprova movimento físico.");
  else if (type === "event_when_servo_state") block.setTooltip("Comando aceito confirma o envio do ângulo ao módulo; o servo não possui realimentação para confirmar que chegou à posição.");
  else if (type === "module_stepper_move") block.setTooltip("Valores negativos invertem o sentido de giro. A unidade selecionada é preservada.");
  else if (advanced.size || ["module_servo_position", "display_set_position_preset"].includes(type)) {
    block.setTooltip("Campos de outros modos preservam seus valores e conexões.");
  }
  apply();
}
