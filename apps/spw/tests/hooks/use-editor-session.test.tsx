// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createProject } from "../../src/lib/project";
import { useEditorSession } from "../../src/hooks/use-editor-session";
import { EXAMPLE_PROJECTS, RETIRED_EXAMPLE_IDS } from "../../src/components/blockly/workspace-templates";
import * as storage from "../../src/lib/storage";

vi.mock("../../src/lib/storage", async importOriginal => {
  const actual = await importOriginal<typeof import("../../src/lib/storage")>();
  return {
    ...actual,
    ensureLocalProject: vi.fn(async () => {}),
    listLocalProjects: vi.fn(async () => []),
    readLocalDraft: vi.fn(() => null),
    readLocalSession: vi.fn(actual.readLocalSession),
    restoreDocument: vi.fn(actual.restoreDocument),
    writeLocalSession: vi.fn(actual.writeLocalSession),
    saveLocalProject: vi.fn(async (project) => project),
    deleteLocalProject: vi.fn(async () => {}),
  };
});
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
  vi.mocked(storage.ensureLocalProject).mockImplementation(async () => {});
  vi.mocked(storage.deleteLocalProject).mockImplementation(async () => {});
  localStorage.clear();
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

it("replaces the retired starter collection without touching user-created projects", async () => {
  const custom = createProject("Meu projeto", { custom: 1 }, "custom code");
  vi.mocked(storage.listLocalProjects).mockResolvedValue([custom]);
  await mount();
  expect(vi.mocked(storage.deleteLocalProject).mock.calls.map(([id]) => id)).toEqual([...RETIRED_EXAMPLE_IDS]);
  expect(storage.deleteLocalProject).not.toHaveBeenCalledWith(custom.id);
  expect(storage.ensureLocalProject).toHaveBeenCalledTimes(EXAMPLE_PROJECTS.length);
  expect(session.projects[0].workspace).toEqual({ custom: 1 });
});
it("updates an opened project under the same id and name without creating another file", async () => {
  const original = createProject("Projeto existente", { value: 1 }, "old code");
  vi.mocked(storage.listLocalProjects).mockResolvedValue([original]);
  await mount();
  await act(async () => session.openProject(original));
  const id = session.activeDocument.id;
  await act(async () => session.updateWorkspace(id, "new code", { value: 2 }));
  await act(async () => { await session.saveDocument(id); });
  expect(storage.saveLocalProject).toHaveBeenCalledWith(expect.objectContaining({
    id: original.id, name: original.name, createdAt: original.createdAt,
    workspace: { value: 2 }, generatedPython: "new code",
  }));
  expect(session.projects.filter(project => project.id === original.id)).toHaveLength(1);
  expect(session.activeDocument.saved?.workspace).toEqual({ value: 2 });
  await act(async () => session.updateWorkspace(id, "newer code", { value: 3 }));
  await act(async () => { await session.saveDocument(id); });
  expect(session.projects).toHaveLength(1);
  expect(session.projects[0]).toMatchObject({ id: original.id, name: original.name, workspace: { value: 3 } });
});
it("saves a project opened from the SER through its writer without creating a local copy", async () => {
  const project = createProject("No SER", { value: 1 }, "code");
  await mount();
  await act(async () => session.openProject(project, "device"));
  const id = session.activeDocument.id;
  await act(async () => session.updateWorkspace(id, "updated", { value: 2 }));
  const writer = vi.fn(async (value: typeof project) => value);
  await act(async () => { await session.saveDocument(id, undefined, false, writer, "device"); });
  expect(writer).toHaveBeenCalledWith(expect.objectContaining({ id: project.id, workspace: { value: 2 } }));
  expect(storage.saveLocalProject).not.toHaveBeenCalled();
  expect(session.activeDocument.origin).toBe("device");
  expect(session.activeDocument.saved?.id).toBe(project.id);
});

it("restores all tabs, their order, independent drafts and active selection after reload", async () => {
  const local = createProject("Local", { value: "saved local" }, "saved local");
  const remote = createProject("SER", { value: "saved remote" }, "saved remote");
  vi.mocked(storage.listLocalProjects).mockResolvedValue([local]);
  await mount();
  const draftId = session.activeDocument.id;
  await act(async () => { session.updateWorkspace(draftId, "unsaved python", { value: "draft" }); });
  await act(async () => session.openProject(local));
  const localId = session.activeDocument.id;
  await act(async () => { session.updateWorkspace(localId, "edited local", { value: "local draft" }); });
  await act(async () => session.openProject(remote, "device"));
  const remoteId = session.activeDocument.id;
  await act(async () => { session.updateWorkspace(remoteId, "edited remote", { value: "remote draft" }); });
  await act(async () => session.selectDocument(localId));
  await act(async () => root.unmount());
  root = createRoot(container);
  await mount();
  expect(session.documents.map(item => item.id)).toEqual([draftId, localId, remoteId]);
  expect(session.activeDocument.id).toBe(localId);
  expect(session.documents.map(item => item.code)).toEqual(["unsaved python", "edited local", "edited remote"]);
  expect(session.documents.map(item => item.workspace)).toEqual([{ value: "draft" }, { value: "local draft" }, { value: "remote draft" }]);
  expect(session.documents[0].saved).toBeNull();
  expect(session.documents[1].saved).toEqual(local);
  expect(session.documents[2]).toMatchObject({ origin: "device", saved: remote });
  await act(async () => session.closeDocument(remoteId));
  await act(async () => root.unmount()); root = createRoot(container); await mount();
  expect(session.documents.map(item => item.id)).toEqual([draftId, localId]);
  expect(session.activeDocument.id).toBe(localId);
});

it("removes the retired audio example and restores the infrared recorder", async () => {
  const previous = {
    ...createProject("Áudio: microfone e alto-falante", { edited: true }, "# minhas alterações"),
    id: "ca000009-0000-4000-8000-000000000009",
  };
  const projects = new Map([[previous.id, previous]]);
  vi.mocked(storage.deleteLocalProject).mockImplementation(async id => { projects.delete(id); });
  vi.mocked(storage.ensureLocalProject).mockImplementation(async (id, create) => {
    if (!projects.has(id)) projects.set(id, create());
  });
  vi.mocked(storage.listLocalProjects).mockImplementation(async () => [...projects.values()]);
  await mount();
  expect(session.projects.find(project => project.id === previous.id)).toBeUndefined();
  const recorder = session.projects.find(project => project.name === "Áudio: gravar e ouvir com infravermelhos");
  expect(recorder).toBeDefined();
  expect(recorder!.id).not.toBe(previous.id);
  expect(JSON.stringify(recorder!.workspace)).toContain("native_microphone_record_while");
  expect(storage.deleteLocalProject).toHaveBeenCalledWith(previous.id);
});
