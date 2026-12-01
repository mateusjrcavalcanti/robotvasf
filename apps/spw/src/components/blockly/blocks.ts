import * as Blockly from "blockly/core";

import type { BlockArg, BlockDefinition } from "./block-catalog";
import { catalog } from "./block-catalog";

import { moduleAddressOptions } from "./module-options";

function argToBlocklyJson(arg: BlockArg) {
  switch (arg.kind) {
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
      return {
        type: "field_dropdown",
        name: arg.name,
        options: function(this: Blockly.FieldDropdown) {
          const block = this.getSourceBlock();
          return moduleAddressOptions(arg.moduleKind, block?.isInFlyout ? null : this.getValue());
        },
      };
    case "checkbox":
      return { type: "field_checkbox", name: arg.name, checked: arg.checked };
    case "dropdown":
      return { type: "field_dropdown", name: arg.name, options: arg.options };
    case "value_number":
      return { type: "input_value", name: arg.name, check: "Number" };
    case "value_string":
      return { type: "input_value", name: arg.name, check: ["String", "Number", "Boolean"] };
    case "value_boolean":
      return { type: "input_value", name: arg.name, check: "Boolean" };
    case "statement":
      return { type: "input_statement", name: arg.name };
  }
}

function blockToBlocklyJson(block: BlockDefinition) {
  const json: Record<string, unknown> = {
    type: block.type,
    message0: block.message0,
    args0: block.args.map(argToBlocklyJson),
    colour: block.colour,
  };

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

export function registerBlocks() {
  Blockly.common.defineBlocks(
    Blockly.common.createBlockDefinitionsFromJsonArray(catalogDefinitions),
  );
}
