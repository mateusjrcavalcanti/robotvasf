import * as Blockly from "blockly/core";
import { resourcesOf, type ModuleResource } from "../../lib/project-modules";
const keys = new WeakMap<Blockly.Workspace, string>();
const resources = new WeakMap<Blockly.Workspace, ModuleResource[]>();
let active: ModuleResource[] | undefined;
export const workspaceResources = (workspace?: Blockly.Workspace | null) => workspace?.isFlyout ? active : workspace ? resources.get(workspace) : undefined;
export function activateResources(items: ModuleResource[]) { active = items; }
export function registerResourceSerializer() {
  Blockly.serialization.registry.register("moduleResources", {
    priority: 100,
    save: workspace => { const items = resources.get(workspace); return items ? { version: 1, key: keys.get(workspace), items } : null; },
    load: (state, workspace) => { resources.set(workspace, resourcesOf({ moduleResources: state })); keys.set(workspace, String((state as { key?: string }).key ?? "")); },
    clear: workspace => { resources.delete(workspace); keys.delete(workspace); },
  });
}
