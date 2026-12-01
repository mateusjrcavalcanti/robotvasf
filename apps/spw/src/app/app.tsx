import { useCallback, useEffect, useRef, useState } from "react";
import { useEditorSession } from "../hooks/use-editor-session";
import { useSerPin } from "../hooks/use-ser-pin";
import { SerPinDialog } from "../components/ser-pin-dialog";
import { SerDataDialog } from "../components/ser-data-dialog";
import { SerMediaDialog } from "../components/ser-media-dialog";
import { sendSerAssets } from "../lib/ser-assets";
import { isDocumentDirty, type EditorDocument } from "../lib/project";
import { readStoredTheme, writeStoredTheme } from "../lib/storage";
import { AppMenu } from "../components/app-menu";
import { BlocklyEditor, type WorkspaceSnapshot } from "../components/blockly";
import { ProjectFileDialog } from "../components/project-file-dialog";
import { ProjectTabs } from "../components/project-tabs";
import { CloseTabDialog } from "../components/close-tab-dialog";
import { CodeDialog } from "../components/code-dialog";
import { HelpDialog } from "../components/help-dialog";
import { SerClient, type SerModule, type SerData } from "../lib/ser-client";
import { serTransport } from "../lib/ser-transport";
import { serProgram } from "../components/blockly/ser-program";
import { clearHubModules, setHubModules } from "../components/blockly/module-options";
import { catalog } from "../components/blockly/block-catalog";

export function App() {
  const session = useEditorSession();
  const pin = useSerPin();
  const { activeDocument: document, busy, ready } = session;
  const [paletteWidth, setPaletteWidth] = useState(0);
  const [theme, setTheme] = useState(readStoredTheme);
  const [showCode, setShowCode] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [dataOpen, setDataOpen] = useState(false);
  const [dataValues, setDataValues] = useState<SerData[]>([]);
  const [mediaOpen, setMediaOpen] = useState(false);
  const [libraryMode, setLibraryMode] = useState<"open" | "save" | null>(null);
  const [pendingClose, setPendingClose] = useState<EditorDocument | null>(null);
  const closeTrigger = useRef<HTMLButtonElement | null>(null);
  const [notice, setNotice] = useState("");
  const ser = useRef<SerClient | null>(null);
  const executionId = useRef<number | null>(null);
  const [activeExecutionId, setActiveExecutionId] = useState<number | null>(null);
  function setExecutionId(value: number | null) {
    executionId.current = value;
    setActiveExecutionId(value);
  }
  const transfer = useRef<AbortController | null>(null);
  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [executing, setExecuting] = useState(false);
  const [serModules, setSerModules] = useState<SerModule[]>([]);
  function updateModules(modules: SerModule[]) {
    setSerModules(modules);
    setHubModules(modules.map(module => ({
      address: module.address, kind: module.capabilities.includes("ambiental") ? "environment" : "",
      label: module.name, available: true, actions: module.capabilities,
    })));
  }
  function references(value: unknown): number[] {
    if (!value || typeof value !== "object") return [];
    const object = value as Record<string, unknown>;
    const fields = object.fields as Record<string, unknown> | undefined;
    const address = fields && "ADDRESS" in fields ? Number(fields.ADDRESS) : null;
    const definition = catalog.blocks.find(block => block.type === object.type);
    const argument = definition?.args.find(arg => arg.kind === "module_address");
    const module = serModules.find(module => module.address === address);
    const capability = argument?.kind === "module_address" ? argument.moduleKind === "environment" ? "ambiental" : argument.moduleKind : null;
    const valid = module && (!capability || module.capabilities.includes(capability)) &&
      (object.type !== "module_infrared" || Number(fields?.CHANNEL ?? 0) < (address === 1 || address === 2 ? 2 : 1));
    return [
      ...(address !== null && !valid ? [address] : []),
      ...Object.values(object).flatMap(references),
    ];
  }
  const missing = [...new Set(references(document.workspace))];
  useEffect(() => () => ser.current?.disconnect(), []);

  async function connectSer() {
    if (connecting || connected) return;
    setConnecting(true);
    setNotice("Conectando ao SER…");
    const client = new SerClient();
    client.requestPin = pin.requestPin;
    ser.current = client;
    client.onModules = modules => {
      if (ser.current === client) updateModules(modules);
    };
    client.onData = item => {
      if (ser.current !== client) return;
      // Events may arrive before the start reply; accept only the current/new run.
      if (executionId.current !== null && item.execution_id !== executionId.current) return;
      setDataValues(previous => [...previous, item].slice(-32));
    };
    client.onExecution = reply => {
      if (ser.current !== client) return;
      if (reply.execution_id !== executionId.current) return;
      setExecutionId(null);
      setExecuting(false);
      setNotice(reply.type === "execution.completed" ? "Execução concluída no SER" : reply.message ?? "Execução interrompida");
    };
    client.onDisconnect = () => {
      if (ser.current !== client) return;
      ser.current = null;
      transfer.current?.abort(new Error("SER desconectado"));
      setExecutionId(null);
      pin.finish(null);
      setConnected(false);
      clearHubModules();
      setSerModules([]);
      setExecuting(false);
      setNotice("SER desconectado");
    };
    try {
      const reply = await client.connect(serTransport());
      if (ser.current !== client) throw new Error("SER desconectado durante a conexão");
      updateModules(reply.modules ?? []);
      setConnected(true);
      setExecuting(reply.execution?.status === "running");
      setExecutionId(reply.execution?.status === "running" ? reply.execution.id : null);
      setNotice("SER conectado");
    } catch (error) {
      if (ser.current === client) ser.current = null;
      pin.finish(null);
      client.disconnect();
      setNotice(error instanceof Error ? error.message : "Falha ao conectar");
    } finally {
      setConnecting(false);
    }
  }

  async function executeSer() {
    if (!connected || !ser.current || executing || missing.length) return;
    setExecuting(true);
    setDataValues([]);
    setExecutionId(null);
    const controller = new AbortController();
    transfer.current = controller;
    try {
      const snapshot = capture.current?.();
      const program = serProgram(snapshot?.workspace ?? document.workspace);
      const assets = document.assets ?? [];
      await sendSerAssets(ser.current, assets, setNotice, controller.signal);
      const accepted = await ser.current.command("program.upload", { ...program,
        assets: assets.map(({ name, sha256 }) => ({ name, sha256 })) });
      setNotice("Executando no SER");
      controller.signal.throwIfAborted();
      const started = await ser.current.command("program.start", { program_id: accepted.program_id });
      setExecutionId(started.execution_id ?? null);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Falha de execução");
      setExecuting(false);
    } finally {
      if (transfer.current === controller) transfer.current = null;
    }
  }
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
          {missing.length > 0 && <span role="alert">Módulos ou recursos indisponíveis: {missing.map(address => `0x${address.toString(16).padStart(2, "0")}`).join(", ")}</span>}
          <AppMenu
            disabled={busy || !ready}
            theme={theme}
            device={{
              connected, connecting, executing,
              canExecute: ready && !busy && connected && !executing && missing.length === 0,
              onData: () => setDataOpen(true),
              onConnect: () => void connectSer(),
              onDisconnect: () => ser.current?.disconnect(),
              onExecute: () => void executeSer(),
              onStop: () => {
                transfer.current?.abort(new Error("Envio interrompido"));
                void ser.current?.command("program.stop", {}).catch(error => setNotice(String(error)));
              },
            }}
            onNew={() => beforeAction(session.createDocument)}
            onOpen={() => beforeAction(() => setLibraryMode("open"))}
            onSave={() => void requestSave()}
            onMedia={() => setMediaOpen(true)}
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
              executeDisabled={!connected || executing || missing.length > 0}
              onExecute={() => void executeSer()}
            />
          ) : (
            <p role="status" className="p-4 text-sm text-muted-foreground">
              Carregando projetos locais…
            </p>
          )}
        </div>
      </section>
      {dataOpen && <SerDataDialog active={connected && executing && activeExecutionId !== null} values={dataValues}
        onClose={() => setDataOpen(false)} onSend={async (channel, value) => {
          if (!ser.current || executionId.current === null) throw Error("Nenhuma execução ativa");
          await ser.current.sendInput(executionId.current, channel, value);
        }} />}
      {pin.open && <SerPinDialog onConfirm={pin.finish} onCancel={() => pin.finish(null)} />}
      {mediaOpen && <SerMediaDialog key={document.id} assets={document.assets ?? []}
        onChange={assets => session.updateAssets(document.id, assets)} onClose={() => setMediaOpen(false)} />}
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
