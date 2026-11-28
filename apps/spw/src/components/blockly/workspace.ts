import { registerContinuousToolbox } from "@blockly/continuous-toolbox";
import * as Blockly from "blockly";
import * as PtBr from "blockly/msg/pt-br";

import "blockly/blocks";

import { registerBlocks } from "./blocks";
import { pythonGenerator, registerPythonGenerators } from "./generators";

let registered = false;

export function registerBlockly() {
  if (registered) return;
  registerBlocks();
  registerPythonGenerators();
  registerContinuousToolbox();
  Blockly.registry.register(
    Blockly.registry.Type.FLYOUT_INFLATER,
    "category",
    Blockly.SeparatorFlyoutInflater,
    true,
  );
  try {
    const localeModule = PtBr as Record<string, unknown>;
    const locale = (localeModule["default"] ?? localeModule) as Record<string, string>;
    Blockly.setLocale(locale);
  } catch {
    // Blockly can use its default locale if the bundled pt-BR module changes.
  }
  registered = true;
}

export function generatePythonFromWorkspaceJson(workspaceJson: Record<string, unknown>) {
  registerBlockly();
  const workspace = new Blockly.Workspace();
  try {
    Blockly.serialization.workspaces.load(workspaceJson, workspace, { recordUndo: false });
    return pythonGenerator.workspaceToCode(workspace);
  } finally {
    workspace.dispose();
  }
}
