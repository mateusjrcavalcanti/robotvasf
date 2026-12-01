import { useCallback, useEffect, useRef, useState } from "react";
import {
  newDocument,
  isDocumentDirty,
  projectFromDocument,
  type EditorDocument,
  type RobotProject,
  type WorkspaceJson,
} from "../lib/project";
import {
  deleteLocalProject,
  ensureLocalProject,
  listLocalProjects,
  readLocalDraft,
  restoreDocument,
  saveLocalProject,
  writeLocalDraft,
} from "../lib/storage";
import { HELLO_WORLD_WORKSPACE_JSON } from "../components/blockly/workspace-templates";
import { generatePythonFromWorkspaceJson } from "../components/blockly/workspace";

const helloWorldId = "4b169f32-c741-4cee-b69d-afc288f89a9f";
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
    const document = current.current.documents.find(
      (item) => item.id === current.current.selectedId,
    );
    if (!document) return;
    try {
      writeLocalDraft(document);
    } catch {
      setMessage("O navegador não conseguiu salvar o rascunho.");
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    let cancelled = false;
    async function initialize() {
      let draft: ReturnType<typeof readLocalDraft> = null;
      try {
        draft = readLocalDraft();
      } catch {
        setMessage("Não foi possível restaurar o rascunho.");
      }
      let projects: RobotProject[] = [];
      try {
        await ensureLocalProject(helloWorldId, () => ({
          ...projectFromDocument({
            ...newDocument(),
            name: "Hello World",
            workspace: HELLO_WORLD_WORKSPACE_JSON,
            code: generatePythonFromWorkspaceJson(HELLO_WORLD_WORKSPACE_JSON),
          }),
          id: helloWorldId,
        }));
        projects = await listLocalProjects();
      } catch {
        if (!cancelled) setMessage("Falha ao carregar projetos locais.");
      }
      if (cancelled) return;
      commit((previous) => {
        const document = draft ? restoreDocument(draft, projects) : previous.documents[0];
        return { documents: [document], selectedId: document.id, projects };
      });
      setReady(true);
    }
    void initialize();
    return () => {
      cancelled = true;
      mounted.current = false;
    };
  }, [commit]);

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

  function openProject(project: RobotProject) {
    if (lock.current) return;
    const existing = current.current.documents.find(
      (document) => document.saved?.id === project.id,
    );
    if (existing) {
      selectDocument(existing.id);
      return;
    }
    const document = newDocument(project);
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

  async function saveDocument(id: string, name?: string, close = false) {
    return operate(async () => {
      const document = current.current.documents.find((item) => item.id === id);
      if (!document) throw new Error("O documento não está mais aberto.");
      const snapshot = projectFromDocument(document, name ?? document.name);
      const saved = await saveLocalProject(snapshot);
      commit((previous) => ({
        ...previous,
        projects: [...previous.projects.filter((item) => item.id !== saved.id), saved],
        documents: previous.documents.map((item) =>
          item.id === id
            ? {
                ...item,
                name: item.name === document.name ? saved.name : item.name,
                saved,
              }
            : item,
        ),
      }));
      if (close) removeDocument(id);
      if (mounted.current) setMessage("Projeto salvo neste navegador.");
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
          document.saved?.id === saved.id ? { ...document, name: saved.name, saved } : document,
        ),
      }));
    });
  }

  async function renameDocument(id: string, name: string) {
    const document = current.current.documents.find((item) => item.id === id);
    if (!document || !name.trim() || lock.current) return false;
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
          document.saved?.id === id ? { ...document, saved: null } : document,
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
  return {
    updateAssets,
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
