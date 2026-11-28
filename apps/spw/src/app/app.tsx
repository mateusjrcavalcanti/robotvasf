import { useCallback, useEffect, useRef, useState } from "react";
import { useEditorSession } from "../hooks/use-editor-session";
import { isDocumentDirty, type EditorDocument } from "../lib/project";
import { readStoredTheme, writeStoredTheme } from "../lib/storage";
import { AppMenu } from "../components/app-menu";
import { BlocklyEditor, type WorkspaceSnapshot } from "../components/blockly";
import { ProjectFileDialog } from "../components/project-file-dialog";
import { ProjectTabs } from "../components/project-tabs";
import { CloseTabDialog } from "../components/close-tab-dialog";
import { CodeDialog } from "../components/code-dialog";
import { HelpDialog } from "../components/help-dialog";

export function App() {
  const session = useEditorSession();
  const { activeDocument: document, busy, ready } = session;
  const [paletteWidth, setPaletteWidth] = useState(0);
  const [theme, setTheme] = useState(readStoredTheme);
  const [showCode, setShowCode] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [libraryMode, setLibraryMode] = useState<"open" | "save" | null>(null);
  const [pendingClose, setPendingClose] = useState<EditorDocument | null>(null);
  const closeTrigger = useRef<HTMLButtonElement | null>(null);
  const [notice, setNotice] = useState("");
  const capture = useRef<(() => WorkspaceSnapshot | null) | null>(null);
  const editorReady = useCallback((snapshot: (() => WorkspaceSnapshot | null) | null) => {
    capture.current = snapshot;
  }, []);
  const beforeAction = (action: () => void) => {
    capture.current?.();
    setNotice("");
    action();
  };

  useEffect(() => {
    window.document.documentElement.dataset.theme = theme;
    try {
      writeStoredTheme(theme);
    } catch {
      setNotice("Não foi possível salvar a preferência de tema.");
    }
  }, [theme]);

  const requestSave = async () => {
    capture.current?.();
    setNotice("");
    if (!document.name.trim()) {
      setLibraryMode("save");
      return;
    }
    try {
      await session.saveDocument(document.id);
    } catch {
      /* Session publishes the storage failure. */
    }
  };
  function requestClose(item: EditorDocument, trigger: HTMLButtonElement) {
    const snapshot = capture.current?.();
    if (snapshot?.id === item.id) item = { ...item, ...snapshot };
    if (!isDocumentDirty(item)) {
      session.closeDocument(item.id);
      return;
    }
    closeTrigger.current = trigger;
    setPendingClose(item);
  }

  return (
    <main className="flex h-dvh flex-col overflow-hidden bg-background text-foreground">
      <header className="border-b border-border bg-card px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-2 text-sm font-semibold">RobotVASF</h1>
          <AppMenu
            disabled={busy || !ready}
            theme={theme}
            onNew={() => beforeAction(session.createDocument)}
            onOpen={() => beforeAction(() => setLibraryMode("open"))}
            onSave={() => void requestSave()}
            onShowCode={() => beforeAction(() => setShowCode(true))}
            onHelp={() => setHelpOpen(true)}
            onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
          />
          <span className="text-xs text-muted-foreground" role="status">
            {notice || session.message}
          </span>
        </div>
      </header>
      <section className="isolate flex min-h-0 flex-1 flex-col" aria-label="Editor da aba ativa">
        <div
          className="grid min-w-0 shrink-0 items-stretch"
          style={{ gridTemplateColumns: `min(${paletteWidth}px, 100%) minmax(0, 1fr)` }}
        >
          <div className="min-w-0 overflow-hidden border-b border-border bg-card px-3 py-2 text-xs font-medium text-muted-foreground" />
          <ProjectTabs
            documents={session.documents}
            selectedId={document.id}
            disabled={busy || !ready}
            onSelect={(id) => beforeAction(() => session.selectDocument(id))}
            onNew={() => beforeAction(session.createDocument)}
            onClose={requestClose}
            onRename={session.renameDocument}
          />
        </div>
        <div className="relative min-h-0 flex-1 bg-(--blockly-workspace)">
          {ready ? (
            <BlocklyEditor
              document={document}
              onCodeChange={session.updateWorkspace}
              onReady={editorReady}
              onPaletteWidthChange={setPaletteWidth}
              disabled={busy}
              onExecute={() =>
                setNotice(
                  `A execução no robô ainda não está disponível (${document.name.trim() || "Sem nome"}).`,
                )
              }
            />
          ) : (
            <p role="status" className="p-4 text-sm text-muted-foreground">
              Carregando projetos locais…
            </p>
          )}
        </div>
      </section>
      {libraryMode && (
        <ProjectFileDialog
          key={libraryMode}
          mode={libraryMode}
          name={document.name}
          projects={session.projects}
          busy={busy}
          onClose={() => setLibraryMode(null)}
          onOpen={(project) => beforeAction(() => session.openProject(project))}
          onSave={(name) => session.saveDocument(document.id, name)}
          onRename={session.renameProject}
          onDuplicate={session.duplicateProject}
          onDelete={session.deleteProject}
        />
      )}
      {pendingClose && (
        <CloseTabDialog
          key={pendingClose.id}
          document={pendingClose}
          busy={busy}
          trigger={closeTrigger.current}
          onCancel={() => setPendingClose(null)}
          onDiscard={() => session.closeDocument(pendingClose.id)}
          onSave={(name) => session.saveDocument(pendingClose.id, name, true)}
        />
      )}
      <HelpDialog open={helpOpen} onOpenChange={setHelpOpen} />
      <CodeDialog
        code={document.code}
        name={document.name}
        open={showCode}
        onOpenChange={setShowCode}
      />
    </main>
  );
}
