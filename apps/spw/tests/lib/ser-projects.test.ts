// @vitest-environment jsdom
import { webcrypto } from "node:crypto";
import { expect, it, vi } from "vitest";
import { registerBlockly } from "../../src/components/blockly/workspace";
import { createProject } from "../../src/lib/project";
import { saveSerProject } from "../../src/lib/ser-projects";
import type { SerClient } from "../../src/lib/ser-client";

async function savedPayload(workspace: Record<string, unknown>) {
  Object.defineProperty(globalThis, "crypto", { value: webcrypto, configurable: true });
  const parts: Uint8Array[] = [];
  const command = vi.fn(async (type: string, payload: { offset?: number; data?: string }) => {
    if (type === "project.chunk") {
      const bytes = Uint8Array.from(atob(payload.data!), character => character.charCodeAt(0));
      parts.push(bytes);
      return { offset: payload.offset! + bytes.length };
    }
    return {};
  });
  await saveSerProject({ command } as unknown as SerClient, createProject("Teste", workspace, ""));
  return JSON.parse(new TextDecoder().decode(Uint8Array.from(parts.flatMap(part => [...part]))));
}

it("envia o formato executável junto ao projeto salvo no SER", async () => {
  registerBlockly();
  const saved = await savedPayload({ blocks: { languageVersion: 0, blocks: [
    { type: "event_when_program_starts", next: { block: { type: "display_show_text", inputs: { TEXT: { block: { type: "text", fields: { TEXT: "Olá SER" } } } } } } },
  ] } });
  expect(saved.executable.version).toBe(1);
  expect(saved.executable.operations[0]).toMatchObject({ operation: "display.show_text", text: "Olá SER" });
  expect(saved.workspace.blocks.blocks).toHaveLength(1);
});

it("permite salvar rascunhos sem evento de execução", async () => {
  const saved = await savedPayload({});
  expect(saved.name).toBe("Teste");
  expect(saved.executable).toBeUndefined();
});
