import * as Blockly from "blockly/core";
import { installExpansion } from "./block-options";
import { compactLayouts } from "./block-layout";

import type { BlockArg, BlockDefinition } from "./block-catalog";
import { catalog } from "./block-catalog";

import { ModuleAddressField } from "./module-address-field";
import { assetOptions } from "./asset-options";
import { COCO_DROPDOWN_OPTIONS, VOC_DROPDOWN_OPTIONS, KEYPOINT_DROPDOWN_OPTIONS } from "../../lib/vision";
import imagenet from "../../../../../shared/vision/imagenet_labels.json";
import cameraIcon from "./icons/camera.svg?url";
import dataIcon from "./icons/data.svg?url";
import displayIcon from "./icons/display.svg?url";
import environmentIcon from "./icons/environment.svg?url";
import gyroscopeIcon from "./icons/gyroscope.svg?url";
import infraredIcon from "./icons/infrared.svg?url";
import microphoneIcon from "./icons/microphone.svg?url";
import servoIcon from "./icons/servo.svg?url";
import speakerIcon from "./icons/speaker.svg?url";
import stepperIcon from "./icons/stepper.svg?url";

const resourceIcons = {
  camera: { src: cameraIcon, alt: "Câmera" },
  data: { src: dataIcon, alt: "Dados" },
  display: { src: displayIcon, alt: "Tela" },
  environment: { src: environmentIcon, alt: "Módulo ambiental" },
  gyroscope: { src: gyroscopeIcon, alt: "Giroscópio" },
  infrared: { src: infraredIcon, alt: "Módulo infravermelho" },
  microphone: { src: microphoneIcon, alt: "Microfone" },
  servo: { src: servoIcon, alt: "Módulo servomotor" },
  speaker: { src: speakerIcon, alt: "Alto-falante" },
  stepper: { src: stepperIcon, alt: "Módulo motor de passo" },
};

function argToBlocklyJson(arg: BlockArg) {
  switch (arg.kind) {
    case "text_slot":
      return { type: "field_dropdown", name: arg.name, options: function(this: Blockly.FieldDropdown) {
        const source = this.getSourceBlock();
        const options: [string, string][] = (source?.workspace.getAllBlocks(false) ?? [])
          .filter(block => block.type === "display_show_text")
          .map((block, index) => [`Texto ${index + 1}`, block.id]);
        const current = this.getValue();
        if (current && !options.some(([, id]) => id === current)) options.push(["Texto indisponível", current]);
        return options.length ? options : [["Nenhum texto", ""]];
      } };

    case "infrared_channel":
      return { type: "field_dropdown", name: arg.name, options: function(this: Blockly.FieldDropdown) {
        const block = this.getSourceBlock();
        const address = Number(block?.getFieldValue("ADDRESS"));
        const options: [string, string][] = [["1", "0"]];
        if (address === 1 || address === 2) options.push(["2", "1"]);
        else if (!block?.isInFlyout && this.getValue() === "1") options.push(["2 — indisponível", "1"]);
        return options;
      } };
    case "module_address":
      return { type: "field_ser_module_address", name: arg.name, moduleKind: arg.moduleKind };
    case "asset_file":
      return { type: "field_dropdown", name: arg.name, options: function(this: Blockly.FieldDropdown) {
        const block = this.getSourceBlock();
        return assetOptions(arg.assetKind, block?.isInFlyout ? null : this.getValue());
      } };
    case "checkbox":
      return { type: "field_checkbox", name: arg.name, checked: arg.checked };
    case "dropdown":
      return { type: "field_dropdown", name: arg.name, options: arg.options };
    case "vision_class":
      return { type: "field_dropdown", name: arg.name, options: COCO_DROPDOWN_OPTIONS };
    case "voc_class":
      return { type: "field_dropdown", name: arg.name, options: VOC_DROPDOWN_OPTIONS };
    case "pose_point":
      return { type: "field_dropdown", name: arg.name, options: KEYPOINT_DROPDOWN_OPTIONS };
    case "imagenet_search":
      return { type: "field_input", name: arg.name, text: "cat" };
    case "imagenet_class":
      return { type: "field_dropdown", name: arg.name, options: function(this: Blockly.FieldDropdown) {
        const block = this.getSourceBlock();
        const query = String(block?.getFieldValue("SEARCH") ?? "").trim().toLocaleLowerCase();
        const options = imagenet.labels.filter(item => !query || item.name.toLocaleLowerCase().includes(query))
          .slice(0, 25).map((item): [string, string] => [item.name, String(item.id)]);
        const current = this.getValue();
        if (current && !options.some(([, id]) => id === current)) {
          const selected = imagenet.labels.find(item => String(item.id) === current);
          if (selected) options.unshift([selected.name, current]);
        }
        return options.length ? options : [["Nenhuma classe encontrada", current || "0"]];
      } };
    case "value_number":
      return { type: "input_value", name: arg.name, check: "Number" };
    case "value_string":
      return { type: "input_value", name: arg.name, check: ["String", "Number", "Boolean", "Array"] };
    case "value_boolean":
      return { type: "input_value", name: arg.name, check: "Boolean" };
    case "value_list":
      return { type: "input_value", name: arg.name, check: "Array" };
    case "value_any":
      return { type: "input_value", name: arg.name };
    case "statement":
      return { type: "input_statement", name: arg.name };
  }
}

function blockToBlocklyJson(block: BlockDefinition) {
  const icon = block.icon ? resourceIcons[block.icon] : null;
  const layout = compactLayouts[block.type];
  const args = !layout ? block.args.filter(arg => arg.name !== "TRANSITION") : block.args;
  const message = block.message0.replace(/%(\d+)/g, (_, number: string) => {
    const arg = block.args[Number(number) - 1];
    const index = args.indexOf(arg);
    return index < 0 ? "" : `%${index + 1}`;
  });
  const json: Record<string, unknown> = {
    type: block.type,
    message0: icon ? `%1 ${message.replace(/%(\d+)/g, (_, number: string) => `%${Number(number) + 1}`)}` : message,
    args0: icon ? [{ type: "field_image", src: icon.src, width: 24, height: 28, alt: icon.alt }, ...args.map(argToBlocklyJson)] : args.map(argToBlocklyJson),
    colour: block.colour,
    ...(block.inputsInline === undefined ? {} : { inputsInline: block.inputsInline }),
  };

  if (layout) {
    delete json.message0;
    delete json.args0;
    // Explicit dummy rows still separate sections; values and their units stay together.
    json.inputsInline = true;
    layout.forEach((row, index) => {
      const args = row.args.map(name => {
        const arg = block.args.find(candidate => candidate.name === name);
        if (!arg) throw Error(`Campo ${name} ausente no layout ${block.type}`);
        return argToBlocklyJson(arg);
      });
      json[`message${index}`] = index === 0 && icon
        ? `%1 ${row.message.replace(/%(\d+)/g, (_, number: string) => `%${Number(number) + 1}`)}` : row.message;
      json[`args${index}`] = index === 0 && icon
        ? [{ type: "field_image", src: icon.src, width: 24, height: 28, alt: icon.alt }, ...args] : args;
    });
  }

  if (block.nextStatement === null) {
    json.nextStatement = null;
  }

  if (block.shape === "hat") {
    json.nextStatement = null;
  } else if (block.shape === "statement") {
    json.previousStatement = null;
    json.nextStatement = null;
  } else if (block.shape === "value") {
    json.output = block.outputType ?? null;
  }

  return json;
}

const catalogDefinitions = catalog.blocks.map(blockToBlocklyJson);

let moduleFieldRegistered = false;
export function registerBlocks() {
  if (!moduleFieldRegistered) {
    Blockly.fieldRegistry.register("field_ser_module_address", ModuleAddressField);
    moduleFieldRegistered = true;
  }
  const definitions = Blockly.common.createBlockDefinitionsFromJsonArray(catalogDefinitions);
  for (const definition of Object.values(definitions)) {
    const init = definition.init;
    definition.init = function(this: Blockly.Block) { init.call(this); installExpansion(this); };
  }
  Blockly.common.defineBlocks(definitions);
  for (const [type, colour] of Object.entries({ controls_forEach: "#5574CB", lists_create_with: "#5574CB", lists_length: "#5574CB", math_change: "#FF5722" })) {
    const definition = Blockly.Blocks[type];
    if (!definition || definition.spwColour) continue;
    const init = definition.init;
    definition.init = function(this: Blockly.Block) { init.call(this); this.setColour(colour); };
    definition.spwColour = true;
  }
}
