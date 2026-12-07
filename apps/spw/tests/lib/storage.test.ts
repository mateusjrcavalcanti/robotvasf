import { beforeEach, expect, it, vi } from "vitest";
import { createProject, isDocumentDirty, newDocument, projectFromDocument } from "../../src/lib/project";
import {
  readLocalDraft,
  readLocalSession,
  writeLocalSession,
  readStoredTheme,
  restoreDocument,
  writeLocalDraft,
  writeStoredTheme,
} from "../../src/lib/storage";

const values = new Map<string, string>();
beforeEach(() => {
  values.clear();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
  });
});
it("reads a legacy v1 draft without accepting it as the saved baseline", () => {
  const project = createProject("saved", { value: 1 }, "one");
  values.set(
    "spw-local-draft",
    JSON.stringify({ ...project, name: "edited", workspace: { value: 2 } }),
  );
  const document = restoreDocument(readLocalDraft()!, [project]);
  expect(document.saved).toEqual(project);
  expect(document.workspace).toEqual({ value: 2 });
  expect(isDocumentDirty(document)).toBe(true);
});
it("reads an unnamed legacy draft and round-trips the same storage key", () => {
  values.set(
    "spw-local-draft",
    JSON.stringify({ schemaVersion: 1, name: "", workspace: { value: 1 }, generatedPython: "one" }),
  );
  const document = restoreDocument(readLocalDraft()!, []);
  expect(document.saved).toBeNull();
  writeLocalDraft(document);
  expect(readLocalDraft()?.workspace).toEqual({ value: 1 });
});
it("keeps a deleted project's draft as an unsaved document", () => {
  const project = createProject("A", { value: 1 }, "one");
  values.set("spw-local-draft", JSON.stringify(project));
  const document = restoreDocument(readLocalDraft()!, []);
  expect(document.saved).toBeNull();
  expect(document.name).toBe("A");
  expect(isDocumentDirty(document)).toBe(true);
});
it.each([
  "{",
  "null",
  '{"name":3,"workspace":[]}',
  '{"schemaVersion":2,"name":"A","workspace":{}}',
])("rejects malformed draft %s", (value) => {
  values.set("spw-local-draft", value);
  expect(() => readLocalDraft()).toThrow();
});
it("validates and persists the theme using the existing key", () => {
  values.set("spw-theme", "invalid");
  expect(readStoredTheme()).toBe("dark");
  writeStoredTheme("light");
  expect(readStoredTheme()).toBe("light");
});
it("handles a blocked theme read and exposes failed draft writes", () => {
  vi.stubGlobal("localStorage", {
    getItem() {
      throw new Error("blocked");
    },
    setItem() {
      throw new Error("quota");
    },
  });
  expect(readStoredTheme()).toBe("dark");
  expect(() => writeLocalDraft(newDocument())).toThrow("quota");
});
it("uses the persisted identity when saving a modified document", () => {
  const project = createProject("A", { value: 1 }, "one");
  const document = { ...newDocument(project), workspace: { value: 2 }, code: "two" };
  const saved = projectFromDocument(document, "B");
  expect(saved.id).toBe(project.id);
  expect(saved.createdAt).toBe(project.createdAt);
  expect(saved.workspace).toEqual({ value: 2 });
  expect(saved.name).toBe("B");
  expect(isDocumentDirty(newDocument(saved))).toBe(false);
});

it("round-trips a whole editor session including inactive unsaved and remote documents", () => {
  const first = { ...newDocument(), name: "Rascunho", workspace: { x: 1 }, code: "first" };
  const remote = newDocument(createProject("No SER", { x: 2 }, "remote"), "device");
  writeLocalSession([first, remote], first.id);
  const stored = readLocalSession()!;
  expect(stored.selectedId).toBe(first.id);
  expect(stored.documents.map(item => item.tabId)).toEqual([first.id, remote.id]);
  expect(restoreDocument(stored.documents[0].draft, []).workspace).toEqual({ x: 1 });
  expect(restoreDocument(stored.documents[1].draft, []).saved).toEqual(remote.saved);
});
it("rejects duplicate tab identities and an active tab missing from the session", () => {
  const document = newDocument();
  expect(() => writeLocalSession([document, document], document.id)).toThrow();
  expect(() => writeLocalSession([document], crypto.randomUUID())).toThrow();
});
