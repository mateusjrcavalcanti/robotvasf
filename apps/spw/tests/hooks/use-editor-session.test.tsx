// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createProject } from "../../src/lib/project";
import { useEditorSession } from "../../src/hooks/use-editor-session";
import * as storage from "../../src/lib/storage";

vi.mock("../../src/lib/storage", () => ({
  ensureLocalProject: vi.fn(async () => {}),
  listLocalProjects: vi.fn(async () => []),
  readLocalDraft: vi.fn(() => null),
  restoreDocument: vi.fn(),
  writeLocalDraft: vi.fn(),
  saveLocalProject: vi.fn(async (project) => project),
  deleteLocalProject: vi.fn(async () => {}),
}));
vi.mock("../../src/components/blockly/workspace", () => ({
  generatePythonFromWorkspaceJson: () => "# hello",
}));
let session: ReturnType<typeof useEditorSession>;
let root: ReturnType<typeof createRoot>;
let container: HTMLDivElement;
function Harness() {
  session = useEditorSession();
  return null;
}
beforeEach(async () => {
  vi.clearAllMocks();
  vi.mocked(storage.readLocalDraft).mockReturnValue(null);
  vi.mocked(storage.listLocalProjects).mockResolvedValue([]);
  vi.mocked(storage.saveLocalProject).mockImplementation(async (project) => project);
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});
afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});
async function mount() {
  await act(async () => root.render(<Harness />));
  expect(session.ready).toBe(true);
}

it("preserves the independent contents of three documents", async () => {
  await mount();
  const ids: string[] = [];
  for (let index = 0; index < 3; index++) {
    if (index) await act(async () => session.createDocument());
    const id = session.activeDocument.id;
    ids.push(id);
    await act(async () => session.updateWorkspace(id, `code ${index}`, { value: index }));
  }
  for (let index = 0; index < 3; index++) {
    await act(async () => session.selectDocument(ids[index]));
    expect(session.activeDocument.workspace).toEqual({ value: index });
    expect(session.activeDocument.code).toBe(`code ${index}`);
  }
});
it("saves the requested document and closes it without changing another document", async () => {
  await mount();
  const id = session.activeDocument.id;
  await act(async () => session.updateWorkspace(id, "python A", { value: "A" }));
  await act(async () => session.createDocument());
  const other = session.activeDocument.id;
  await act(async () => session.updateWorkspace(other, "python B", { value: "B" }));
  await act(async () => {
    await session.saveDocument(id, "Saved A", true);
  });
  expect(storage.saveLocalProject).toHaveBeenCalledWith(
    expect.objectContaining({ name: "Saved A", workspace: { value: "A" } }),
  );
  expect(session.documents.map((document) => document.id)).toEqual([other]);
  expect(session.activeDocument.code).toBe("python B");
});
it("keeps an unsaved document open after storage failure", async () => {
  await mount();
  const id = session.activeDocument.id;
  vi.mocked(storage.saveLocalProject).mockRejectedValueOnce(new Error("Disk unavailable"));
  await act(async () => {
    await expect(session.saveDocument(id, "A", true)).rejects.toThrow("Disk unavailable");
  });
  expect(session.documents[0].id).toBe(id);
  expect(session.activeDocument.saved).toBeNull();
  expect(session.busy).toBe(false);
});
it("replaces the last closed document with a blank document", async () => {
  await mount();
  const id = session.activeDocument.id;
  await act(async () => session.closeDocument(id));
  expect(session.documents).toHaveLength(1);
  expect(session.activeDocument.id).not.toBe(id);
  expect(session.activeDocument.workspace).toEqual({});
});
it("reuses an already opened project", async () => {
  await mount();
  const project = createProject("A", { block: "A" }, "A");
  await act(async () => session.openProject(project));
  const id = session.activeDocument.id;
  await act(async () => session.openProject(project));
  expect(session.activeDocument.id).toBe(id);
  expect(session.documents).toHaveLength(2);
});
it("keeps editing contents while renaming and deleting a saved project", async () => {
  const project = createProject("A", { block: "saved" }, "saved");
  vi.mocked(storage.listLocalProjects).mockResolvedValue([project]);
  await mount();
  await act(async () => session.openProject(project));
  const id = session.activeDocument.id;
  await act(async () => session.updateWorkspace(id, "edited", { block: "edited" }));
  await act(async () => {
    await session.renameDocument(id, "Renamed");
  });
  expect(session.activeDocument.name).toBe("Renamed");
  expect(session.activeDocument.workspace).toEqual({ block: "edited" });
  expect(session.activeDocument.saved?.workspace).toEqual({ block: "saved" });
  await act(async () => {
    await session.deleteProject(project.id);
  });
  expect(session.activeDocument.saved).toBeNull();
  expect(session.activeDocument.code).toBe("edited");
});
it("does not let selection change during an in-flight save", async () => {
  await mount();
  const first = session.activeDocument.id;
  await act(async () => session.createDocument());
  const second = session.activeDocument.id;
  let finish!: (project: ReturnType<typeof createProject>) => void;
  vi.mocked(storage.saveLocalProject).mockImplementationOnce(
    (project) =>
      new Promise((resolve) => {
        finish = () => resolve(project);
      }),
  );
  let saving!: Promise<boolean>;
  await act(async () => {
    saving = session.saveDocument(second, "B");
  });
  await act(async () => session.selectDocument(first));
  expect(session.activeDocument.id).toBe(second);
  await act(async () => {
    finish(createProject("unused", {}, ""));
    await saving;
  });
  expect(session.activeDocument.saved?.name).toBe("B");
});
it("continues editing when default-project initialization fails", async () => {
  vi.mocked(storage.ensureLocalProject).mockRejectedValueOnce(new Error("Unavailable"));
  await mount();
  expect(session.message).toContain("Falha");
  await act(async () => session.createDocument());
  expect(session.documents).toHaveLength(2);
});
