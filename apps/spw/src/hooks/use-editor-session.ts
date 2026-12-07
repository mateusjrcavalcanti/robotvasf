import { useCallback, useEffect, useRef, useState } from "react";
import {
  newDocument,
  isDocumentDirty,
  projectFromDocument,
  type EditorDocument,
  type RobotProject,
  type WorkspaceJson,
} from "../lib/project";
import { visionModeChangeReason, type VisionMode } from "../lib/vision";
import {
  deleteLocalProject,
  ensureLocalProject,
  listLocalProjects,
  readLocalDraft,
  restoreDocument,
  saveLocalProject,
  readLocalSession,
  writeLocalSession,
} from "../lib/storage";
import { EXAMPLE_PROJECTS, RETIRED_EXAMPLE_IDS } from "../components/blockly/workspace-templates";
import { generatePythonFromWorkspaceJson } from "../components/blockly/workspace";

type SessionState = { documents: EditorDocument[]; selectedId: string; projects: RobotProject[] };

export function useEditorSession() {
  const [state, setState] = useState<SessionState>(() => {
    const document = newDocument();
    return { documents: [document], selectedId: document.id, projects: [] };
  });
  // Synchronous view of the same state for event callbacks and async completion.
  const current = useRef(state);
  const mounted = useRef(false);
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");

  const commit = useCallback((change: (state: SessionState) => SessionState) => {
    if (!mounted.current) return;
    current.current = change(current.current);
    setState(current.current);
  }, []);

  const persistDraft = useCallback(() => {
    try {
      writeLocalSession(current.current.documents, current.current.selectedId);
      setMessage(previous => previous === "O navegador não conseguiu salvar as abas abertas. Libere espaço e tente salvar novamente." ? "" : previous);
    } catch {
      setMessage("O navegador não conseguiu salvar as abas abertas. Libere espaço e tente salvar novamente.");
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    let cancelled = false;
    async function initialize() {
      let draft: ReturnType<typeof readLocalDraft> = null;
      let savedSession: ReturnType<typeof readLocalSession> = null;
      try {
        savedSession = readLocalSession();
        if (!savedSession) draft = readLocalDraft();
      } catch {
        setMessage("Não foi possível restaurar o rascunho.");
      }
      let projects: RobotProject[] = [];
      let retiredDraft = false;
      try {
        for (const id of RETIRED_EXAMPLE_IDS) await deleteLocalProject(id);
        if (draft?.id && (RETIRED_EXAMPLE_IDS as readonly string[]).includes(draft.id)) {
          draft = null;
          retiredDraft = true;
        }
        for (const example of EXAMPLE_PROJECTS) {
          await ensureLocalProject(example.id, () => ({
            ...projectFromDocument({
              ...newDocument(),
              name: example.name,
              workspace: example.workspace,
              code: generatePythonFromWorkspaceJson(example.workspace),
              visionMode: example.visionMode,
            }),
            id: example.id,
            notes: example.notes,
          }));
        }
        projects = await listLocalProjects();
      } catch {
        if (!cancelled) setMessage("Falha ao carregar projetos locais.");
      }
      if (cancelled) return;
      commit((previous) => {
        const entries = savedSession?.documents.filter(item =>
          !item.draft.id || !(RETIRED_EXAMPLE_IDS as readonly string[]).includes(item.draft.id));
        const documents = entries?.length
          ? entries.map(item => ({ ...restoreDocument(item.draft, projects), id: item.tabId }))
          : [draft ? restoreDocument(draft, projects) : previous.documents[0]];
        const selectedId = documents.some(item => item.id === savedSession?.selectedId)
          ? savedSession!.selectedId : documents[0].id;
        return { documents, selectedId, projects };
      });
      // Migrate the legacy draft and persist any retired-example cleanup.
      if (savedSession || draft || retiredDraft) persistDraft();
      setReady(true);
    }
    void initialize();
    return () => {
      cancelled = true;
      mounted.current = false;
    };
  }, [commit, persistDraft]);

  async function operate(action: () => Promise<void>): Promise<boolean> {
    if (lock.current || !mounted.current) return false;
    lock.current = true;
    setBusy(true);
    try {
      await action();
      if (mounted.current) persistDraft();
      return true;
    } catch (error) {
      const text = error instanceof Error ? error.message : "Não foi possível concluir a operação.";
      if (mounted.current) setMessage(text);
      throw new Error(text);
    } finally {
      lock.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const updateWorkspace = useCallback(
    (id: string, code: string, workspace: WorkspaceJson) => {
      commit((previous) => ({
        ...previous,
        documents: previous.documents.map((document) =>
          document.id === id ? { ...document, code, workspace } : document,
        ),
      }));
      const document = current.current.documents.find((item) => item.id === id);
      if (document && isDocumentDirty(document)) {
        setMessage((previous) => (previous === "Projeto salvo neste navegador." ? "" : previous));
      }
      persistDraft();
    },
    [commit, persistDraft],
  );

  function selectDocument(id: string) {
    if (lock.current || !current.current.documents.some((document) => document.id === id)) return;
    commit((previous) => ({ ...previous, selectedId: id }));
    persistDraft();
    setMessage("");
  }

  function createDocument() {
    if (lock.current) return;
    const document = newDocument();
    commit((previous) => ({
      ...previous,
      documents: [...previous.documents, document],
      selectedId: document.id,
    }));
    persistDraft();
    setMessage("");
  }

  function openProject(project: RobotProject, origin: "local" | "device" = "local") {
    if (lock.current) return;
    const existing = current.current.documents.find(
      (document) => document.saved?.id === project.id && (document.origin ?? "local") === origin,
    );
    if (existing) {
      selectDocument(existing.id);
      return;
    }
    const document = newDocument(project, origin);
    commit((previous) => ({
      ...previous,
      documents: [...previous.documents, document],
      selectedId: document.id,
    }));
    persistDraft();
    setMessage("");
  }

  function closeDocument(id: string) {
    if (lock.current) return;
    removeDocument(id);
    persistDraft();
  }

  function removeDocument(id: string) {
    commit((previous) => {
      const index = previous.documents.findIndex((document) => document.id === id);
      if (index < 0) return previous;
      const remaining = previous.documents.filter((document) => document.id !== id);
      if (!remaining.length) remaining.push(newDocument());
      const selectedId =
        previous.selectedId === id
          ? remaining[Math.min(index, remaining.length - 1)].id
          : previous.selectedId;
      return { ...previous, documents: remaining, selectedId };
    });
  }

  async function saveDocument(id: string, name?: string, close = false, writer = saveLocalProject, origin: "local" | "device" = "local") {
    return operate(async () => {
      const document = current.current.documents.find((item) => item.id === id);
      if (!document) throw new Error("O documento não está mais aberto.");
      const snapshot = projectFromDocument(document, name ?? document.name);
      const saved = await writer(snapshot);
      commit((previous) => ({
        ...previous,
        projects: origin === "local" ? [...previous.projects.filter((item) => item.id !== saved.id), saved] : previous.projects,
        documents: previous.documents.map((item) =>
          item.id === id
            ? {
                ...item,
                name: item.name === document.name ? saved.name : item.name,
                saved,
                origin,
              }
            : item,
        ),
      }));
      if (close) removeDocument(id);
      if (mounted.current) setMessage(origin === "device" ? "Programa salvo no dispositivo" : "Projeto salvo neste navegador.");
    });
  }

  async function renameProject(project: RobotProject, name: string) {
    return operate(async () => {
      if (!name.trim()) throw new Error("Informe o nome do projeto.");
      const saved = await saveLocalProject({
        ...project,
        name: name.trim(),
        updatedAt: new Date().toISOString(),
      });
      commit((previous) => ({
        ...previous,
        projects: previous.projects.map((item) => (item.id === saved.id ? saved : item)),
        documents: previous.documents.map((document) =>
          (document.origin ?? "local") === "local" && document.saved?.id === saved.id ? { ...document, name: saved.name, saved } : document,
        ),
      }));
    });
  }

  async function renameDocument(id: string, name: string, writer = saveLocalProject) {
    const document = current.current.documents.find((item) => item.id === id);
    if (!document || !name.trim() || lock.current) return false;
    if (document.saved && document.origin === "device") return operate(async () => {
      const saved = await writer({ ...document.saved!, name: name.trim(), updatedAt: new Date().toISOString() });
      commit(previous => ({ ...previous, documents: previous.documents.map(item => item.id === id ? { ...item, name: saved.name, saved } : item) }));
    });
    if (document.saved) return renameProject(document.saved, name);
    commit((previous) => ({
      ...previous,
      documents: previous.documents.map((item) =>
        item.id === id ? { ...item, name: name.trim() } : item,
      ),
    }));
    persistDraft();
    return true;
  }

  async function duplicateProject(project: RobotProject) {
    return operate(async () => {
      const copy = await saveLocalProject({
        ...project,
        id: crypto.randomUUID(),
        name: `${project.name} (cópia)`,
        workspace: project.workspace.moduleResources ? { ...project.workspace, moduleResources: { ...(project.workspace.moduleResources as object), key: crypto.randomUUID() } } : project.workspace,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      });
      commit((previous) => ({ ...previous, projects: [...previous.projects, copy] }));
      if (mounted.current) setMessage("Cópia salva neste navegador.");
    });
  }

  async function deleteProject(id: string) {
    return operate(async () => {
      await deleteLocalProject(id);
      commit((previous) => ({
        ...previous,
        projects: previous.projects.filter((item) => item.id !== id),
        documents: previous.documents.map((document) =>
          (document.origin ?? "local") === "local" && document.saved?.id === id ? { ...document, saved: null } : document,
        ),
      }));
      if (mounted.current) setMessage("Projeto excluído do navegador.");
    });
  }

  const activeDocument = state.documents.find((document) => document.id === state.selectedId)!;
  function updateAssets(id: string, assets: NonNullable<EditorDocument["assets"]>) {
    commit(previous => ({ ...previous, documents: previous.documents.map(document =>
      document.id === id ? { ...document, assets } : document) }));
    persistDraft();
  }
  function updateVisionMode(id: string, visionMode: VisionMode) {
    const document = current.current.documents.find(item => item.id === id);
    if (!document || (visionMode !== document.visionMode && visionModeChangeReason(document.workspace, visionMode))) return;
    commit(previous => ({ ...previous, documents: previous.documents.map(document =>
      document.id === id ? { ...document, visionMode } : document) }));
    persistDraft();
  }
  return {
    updateAssets,
    updateVisionMode,
    documents: state.documents,
    activeDocument,
    projects: state.projects,
    busy,
    ready,
    message,
    updateWorkspace,
    selectDocument,
    createDocument,
    openProject,
    closeDocument,
    saveDocument,
    renameDocument,
    renameProject,
    duplicateProject,
    deleteProject,
  };
}
