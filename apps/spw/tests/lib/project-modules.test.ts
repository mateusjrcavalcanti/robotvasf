// @vitest-environment jsdom
import { expect, it } from "vitest";
import * as Blockly from "blockly/core";
import { migrateModuleResources, resourcesOf, suggestBindings, bindingIssues, inventoryFingerprint, readBindings, writeBindings } from "../../src/lib/project-modules";
import { registerBlockly } from "../../src/components/blockly/workspace";
import { serProgram } from "../../src/components/blockly/ser-program";
const resources = [{ id: "left", name: "IR esquerdo", kind: "infravermelho" as const }, { id: "right", name: "IR direito", kind: "infravermelho" as const }];
const modules = [8, 9].map(address => ({ address, name: "IR", capabilities: ["infravermelho"], infrared_channels: 1 }));
it("does not infer physical sides; reuses confirmed bindings and supports swapping", () => {
  expect(suggestBindings(resources, modules)).toEqual({});
  const bindings = suggestBindings(resources, modules, { left: { address: 9, channel: 0 } });
  expect(bindings).toEqual({ left: { address: 9, channel: 0 }, right: { address: 8, channel: 0 } });
  expect(bindingIssues(resources, bindings, modules)).toEqual([]);
  expect(bindingIssues(resources, { left: { address: 8, channel: 0 }, right: { address: 8, channel: 0 } }, modules)[0]).toContain("mesmo módulo/canal");
});
it("supports distinct channels on one module and rejects an unavailable channel", () => {
  const board = [{ address: 1, name: "IR duplo", capabilities: ["infravermelho"], infrared_channels: 2 }];
  expect(bindingIssues(resources, { left: { address: 1, channel: 0 }, right: { address: 1, channel: 1 } }, board)).toEqual([]);
  expect(bindingIssues(resources.slice(0, 1), { left: { address: 8, channel: 1 } }, modules)[0]).toContain("Canal inválido");
});
it("migrates physical fields including LEFT/RIGHT and preserves logical references in Blockly", () => {
  registerBlockly();
  const old = { blocks: { languageVersion: 0, blocks: [{ type: "event_when_ir_pair_changed", fields: { LEFT: "8", RIGHT: "9" } }, { type: "module_infrared", fields: { ADDRESS: "8" } }] } };
  const migrated = migrateModuleResources(old);
  expect(old.blocks.blocks[0].fields.LEFT).toBe("8");
  const items = resourcesOf(migrated);
  expect(items).toHaveLength(2);
  expect(items.map(item => item.name)).toEqual(["IR esquerdo", "IR direito"]);
  const workspace = new Blockly.Workspace();
  try {
    Blockly.serialization.workspaces.load(migrated, workspace);
    const saved = Blockly.serialization.workspaces.save(workspace);
    expect(resourcesOf(saved)).toEqual(items);
    expect(workspace.getBlocksByType("module_infrared")[0].getFieldValue("ADDRESS")).toBe(items[0].id);
    const program = serProgram(saved);
    expect(program.module_resources).toEqual(items);
    expect(JSON.stringify(program.events)).toContain(`"address":"${items[0].id}"`);
  } finally { workspace.dispose(); }
});
it("keeps associations separate for each project and SER", () => {
  localStorage.clear();
  writeBindings("project-a", "ser-a", { left: { address: 8, channel: 0 } });
  expect(readBindings("project-a", "ser-a").left.address).toBe(8);
  expect(readBindings("project-a", "ser-b")).toEqual({});
  expect(readBindings("project-b", "ser-a")).toEqual({});
  expect(inventoryFingerprint(modules)).toBe(inventoryFingerprint([...modules].reverse()));
});
