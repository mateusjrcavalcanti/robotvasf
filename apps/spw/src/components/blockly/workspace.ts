import { registerContinuousToolbox } from "@blockly/continuous-toolbox";
import * as Blockly from "blockly";

import "blockly/blocks";

import { registerResourceSerializer } from "./resource-workspace";
import { PaletteFlyout } from "./palette-flyout";
import { registerBlocks } from "./blocks";
import { pythonGenerator, registerPythonGenerators } from "./generators";
import { spwPtBr } from "./pt-br";
import { migrateMediaWorkspace } from "./migrate-media-workspace";
import { rememberAssetNames } from "./asset-options";

let registered = false;

export function registerBlockly() {
  if (registered) return;
  registerResourceSerializer();
  registerBlocks();
  registerPythonGenerators();
  registerContinuousToolbox();
  Blockly.registry.register(Blockly.registry.Type.FLYOUTS_VERTICAL_TOOLBOX, "SpwPaletteFlyout", PaletteFlyout, true);
  Blockly.registry.register(
    Blockly.registry.Type.FLYOUT_INFLATER,
    "category",
    Blockly.SeparatorFlyoutInflater,
    true,
  );
  Blockly.setLocale(spwPtBr);
  registered = true;
}

export function generatePythonFromWorkspaceJson(workspaceJson: Record<string, unknown>) {
  registerBlockly();
  const workspace = new Blockly.Workspace();
  try {
    const migrated = migrateMediaWorkspace(workspaceJson);
    rememberAssetNames(migrated);
    Blockly.serialization.workspaces.load(migrated, workspace, { recordUndo: false });
    return pythonGenerator.workspaceToCode(workspace);
  } finally {
    workspace.dispose();
  }
}
