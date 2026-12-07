import { useSerState } from "../hooks/use-ser-state";
import { ModuleMappingDialog } from "../components/module-mapping-dialog";
import { resourcesOf, mappingKeyOf, bindingIssues, suggestBindings, readBindings, writeBindings, usedResources, inventoryFingerprint, type ModuleBindings } from "../lib/project-modules";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useEditorSession } from "../hooks/use-editor-session";
import { useSerReconnection } from "../hooks/use-ser-reconnection";
import { useSerPin } from "../hooks/use-ser-pin";
import { SerPinDialog } from "../components/ser-pin-dialog";
import { SerDeviceDialog } from "../components/ser-device-dialog";
import { SerDataDialog } from "../components/ser-data-dialog";
import { ExecutionLogDialog, type ExecutionLogEntry, type ExecutionLogLevel } from "../components/execution-log-dialog";
import { sendSerAssets } from "../lib/ser-assets";
import { isDocumentDirty, projectFromDocument, type EditorDocument } from "../lib/project";
import { saveSerProject } from "../lib/ser-projects";
import { readStoredTheme, writeStoredTheme, type LastSerDevice } from "../lib/storage";
import { pendingNotice } from "../components/header-notices";
import { VisionSettingsDialog, StorageStatusDialog } from "../components/project-settings-dialog";
import { AppMenu } from "../components/app-menu";
import robotvasfLogo from "../../../ser/ui/assets/logo.png";
import { BlocklyEditor, type WorkspaceSnapshot } from "../components/blockly";
import { registerBlockly } from "../components/blockly/workspace";
import { ProjectFileDialog } from "../components/project-file-dialog";
import { ProjectTabs } from "../components/project-tabs";
import { CloseTabDialog } from "../components/close-tab-dialog";
import { CodeDialog } from "../components/code-dialog";
import { HelpDialog } from "../components/help-dialog";
import { SerClient, type SerModule, type SerReading, type SerAsset, type Reply } from "../lib/ser-client";
import { serTransport } from "../lib/ser-transport";
import { serProgram } from "../components/blockly/ser-program";
import { clearHubModules, setHubModules } from "../components/blockly/module-options";
import { setSerAssets } from "../components/blockly/asset-options";
import { catalog } from "../components/blockly/block-catalog";
import {
  VISION_MODES,
  analyzeWorkspaceVision,
  visionModeLabel,
  visionModeChangeReason,
  type SerVisionCapabilities,
  type VisionMode,
} from "../lib/vision";

export function App() {
  const session = useEditorSession();
  const pin = useSerPin();
  const { activeDocument: document, busy, ready } = session;
  const [paletteWidth, setPaletteWidth] = useState(0);
  const [theme, setTheme] = useState(readStoredTheme);
  const [showCode, setShowCode] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [deviceDialog, setDeviceDialog] = useState<"settings" | "info" | null>(null);
  const [inputsOpen, setInputsOpen] = useState(false);
  const [inputChannels, setInputChannels] = useState<string[]>([]);
  const [mappingOpen, setMappingOpen] = useState(false);
  const [deviceKey, setDeviceKey] = useState("");
  const [bindings, setBindings] = useState<ModuleBindings>({});
  const [libraryMode, setLibraryMode] = useState<"open" | "save" | "manage" | null>(null);
  const [pendingClose, setPendingClose] = useState<EditorDocument | null>(null);
  const closeTrigger = useRef<HTMLButtonElement | null>(null);
  const [notice, setNotice] = useState("");
  const ser = useRef<SerClient | null>(null);
  const executionId = useRef<number | null>(null);
  const executionStartedAt = useRef(0);
  function setExecutionId(value: number | null) {
    executionId.current = value;
  }
  const transfer = useRef<AbortController | null>(null);
  const [connected, setConnected] = useState(false);
  const [previousSer, setPreviousSer] = useState<LastSerDevice | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [executing, setExecuting] = useState(false);
  const executingRef = useRef(false);
  const currentProgramId = useRef<number | null>(null);
  const [executionError, setExecutionError] = useState("");
  const [logOpen, setLogOpen] = useState(false);
  const [visionOpen, setVisionOpen] = useState(false);
  const connectionGeneration = useRef(0);
  const reconnection = useSerReconnection({
    attempt: device => connectSer(false, false, device),
    onExhausted: () => setLogOpen(true),
  });
  const [storageOpen, setStorageOpen] = useState(false);
  const [executionLog, setExecutionLog] = useState<ExecutionLogEntry[]>([]);
  const logSequence = useRef(0);
  const live = useSerState(ser.current);
  const serModules = live.modules;
  const serVision = live.vision;
  const [remoteAssets, setRemoteAssets] = useState<SerAsset[]>([]);
  function updateRemoteAssets(assets: SerAsset[]) {
    setRemoteAssets(assets);
    setSerAssets(assets);
  }
  function updateModules(modules: SerModule[]) {
    setHubModules(modules.map(module => ({
      address: module.address, kind: module.capabilities.includes("ambiental") ? "environment" : "",
      label: module.name, available: true, actions: module.capabilities,
    })));
  }
  useEffect(() => { updateModules(serModules); }, [serModules]);
  const addLog = useCallback((message: string, level: ExecutionLogLevel = "info") => {
    const entry: ExecutionLogEntry = {
      id: ++logSequence.current,
      time: new Date().toISOString(),
      level,
      message,
    };
    setExecutionLog(previous => [entry, ...previous].slice(0, 200));
  }, []);

  const setRunExecuting = useCallback((value: boolean) => {
    executingRef.current = value;
    setExecuting(value);
  }, []);

  const completeExecution = useCallback((status: string, value: number | null | undefined,
                                         program: number | null | undefined, message?: string | null) => {
    if (!["completed", "failed", "cancelled"].includes(status)) return;
    const expected = executionId.current;
    if (expected !== null && value != null && value !== expected) return;
    if (expected === null && currentProgramId.current !== null && program != null &&
        program !== currentProgramId.current) return;
    if (expected === null && !executingRef.current) return;
    const id = value ?? expected;
    setRunExecuting(false);
    setExecutionId(null);
    currentProgramId.current = null;
    setInputsOpen(false);
    setInputChannels([]);
    if (status === "completed") {
      setNotice("Execução concluída");
      setExecutionError("");
      addLog(`Execução ${id ?? ""} concluída`.replace("  ", " "), "success");
      return;
    }
    if (status === "cancelled") {
      setNotice("Execução interrompida");
      setExecutionError("");
      addLog(`Execução ${id ?? ""} cancelada`.replace("  ", " "));
      return;
    }
    const detail = message || "Falha na execução";
    setNotice(detail);
    setExecutionError(detail);
    addLog(`Execução ${id ?? ""} falhou: ${detail}`.replace("  ", " "), "error");
  }, [addLog, setRunExecuting]);

  const programIssue = useMemo(() => {
    try {
      registerBlockly();
      serProgram(document.workspace, document.visionMode);
      return null;
    } catch (error) {
      return error instanceof Error ? error.message : String(error);
    }
  }, [document.workspace, document.visionMode]);

  const resources = resourcesOf(document.workspace);
  const resourceKey = JSON.stringify(resources);
  const mappingKey = mappingKeyOf(document.workspace) || document.saved?.id || document.id;
  useEffect(() => {
    if (!connected || !deviceKey) return;
    const next = suggestBindings(resources, serModules, readBindings(mappingKey, deviceKey));
    setBindings(next);
  }, [mappingKey, resourceKey, connected, deviceKey, serModules]);
  useEffect(() => {
    const open = () => { capture.current?.(); setMappingOpen(true); };
    window.addEventListener("robotvasf:map-modules", open);
    return () => window.removeEventListener("robotvasf:map-modules", open);
  }, []);
  const mappingIssues = connected ? bindingIssues(resources, bindings, serModules, usedResources(document.workspace))
    : bindingIssues(resources, {}, [], usedResources(document.workspace)).filter(message => message.startsWith("Selecione") || message.includes("não está cadastrado"));
  const missing = mappingIssues;
  const visionAnalysis = analyzeWorkspaceVision(document.workspace, document.visionMode);
  const visionBlockingReason = visionAnalysis.requiredModes.length > 1
    ? "O programa combina blocos de modos de visão incompatíveis."
    : visionAnalysis.incompatibleTypes.length > 0
      ? `Há blocos incompatíveis com o modo "${visionModeLabel(document.visionMode)}".`
      : connected && visionAnalysis.usesVision && serVision
        ? !serVision.available
          ? "Câmera indisponível no dispositivo conectado."
          : visionAnalysis.requiredModes.some(mode => !serVision.installed_modes.includes(mode))
            ? "Modelo de visão necessário não instalado no dispositivo."
            : visionAnalysis.requiredModes.some(mode => serVision.implemented_modes && !serVision.implemented_modes.includes(mode))
              ? "Modo de visão ainda não implementado no dispositivo."
              : visionAnalysis.requiredModes.some(mode => serVision.ready_modes && !serVision.ready_modes.includes(mode))
                ? "Modo de visão indisponível no momento."
            : null
        : null;
  const executionBlockingReason = visionBlockingReason ??
    (programIssue ? `Não é possível executar: ${programIssue}` : null);
  const executeDisabledReason = !ready ? "Aguarde o carregamento dos projetos."
    : busy ? "Aguarde a operação em andamento."
    : !connected ? "Conecte ao SER pelo menu Dispositivo para executar."
    : executionBlockingReason ?? (missing.length ? missing.join(" ") : executing ? "O programa já está em execução." : undefined);
  useEffect(() => {
    const disconnect = () => releaseSer(true);
    window.addEventListener("pagehide", disconnect);
    window.addEventListener("beforeunload", disconnect);
    return () => {
      window.removeEventListener("pagehide", disconnect);
      window.removeEventListener("beforeunload", disconnect);
      disconnect();
    };
  }, []);

  useEffect(() => {
    if (!executing || !connected) return;
    const timer = setInterval(() => {
      const client = ser.current;
      // Loading the IMX500 model can briefly stall GATT writes. The SER sends
      // terminal execution events, so polling can wait until startup settles.
      if (!client || executionId.current === null || Date.now() - executionStartedAt.current < 60000) return;
      void client.command("execution.status", {}).then(reply => {
        const execution = reply.execution;
        if (!execution || execution.status === "running") return;
        completeExecution(execution.status, execution.id, execution.program_id, execution.error);
      }).catch(() => undefined);
    }, 10000);
    return () => clearInterval(timer);
  }, [executing, connected, completeExecution]);

  function disconnectSer() { releaseSer(false); }

  function releaseSer(preserveSession: boolean) {
    connectionGeneration.current++;
    if (preserveSession) reconnection.suspend();
    else reconnection.stop();
    setPreviousSer(null);
    ser.current?.disconnect();
    setConnecting(false);
    setNotice("Dispositivo desconectado");
  }

  async function connectSer(chooseDevice = true, replace = false, recoveryDevice?: LastSerDevice): Promise<boolean> {
    if (connecting || (connected && !replace)) return false;
    if (!recoveryDevice) reconnection.stop();
    if (replace) disconnectSer();
    const token = ++connectionGeneration.current;
    setConnecting(true);
    setNotice(recoveryDevice ? "Reconectando ao dispositivo" : "Conectando ao dispositivo");
    const client = new SerClient();
    let receivedInventory = false;
    let established = false;
    const executionUpdates: { latest: Reply | null } = { latest: null };
    client.requestPin = pin.requestPin;
    ser.current = client;
    client.onModules = modules => {
      if (ser.current === client) {
        receivedInventory = true;
        updateModules(modules);
      }
    };
    client.onExecution = reply => {
      if (ser.current !== client) return;
      executionUpdates.latest = reply;
      const status = reply.type.replace("execution.", "");
      completeExecution(status, reply.execution_id, reply.program_id, reply.message);
    };
    client.onDisconnect = reason => {
      if (ser.current !== client) return;
      ser.current = null;
      transfer.current?.abort(new Error("Dispositivo desconectado"));
      setExecutionId(null);
      pin.finish(null);
      setConnected(false);
      clearHubModules();
      updateRemoteAssets([]);
      setDeviceDialog(null);
      setInputsOpen(false);
      setInputChannels([]);
      setRunExecuting(false);
      currentProgramId.current = null;
      const involuntary = established && token === connectionGeneration.current;
      const detail = reason?.message;
      setNotice(detail && detail !== "SER desconectado" ? `Conexão com o SER perdida: ${detail}` : "Dispositivo desconectado");
      addLog(detail && detail !== "SER desconectado" ? `SER desconectado: ${detail}` : "SER desconectado", involuntary ? "error" : "info");
      if (involuntary) reconnection.lost();
    };
    addLog("Conectando ao dispositivo");
    try {
      const reply = await client.connect(serTransport(), chooseDevice, recoveryDevice?.id);
      if (ser.current !== client) throw new Error("Dispositivo desconectado durante a conexão");
      setDeviceKey(reply.device_id ?? "");
      // Inventory events may arrive before connect() resolves. Keep the latest
      // event rather than replacing it with an older handshake snapshot.
      if (!receivedInventory) updateModules(reply.modules ?? []);
      const assets = (await client.command("asset.list", {})).assets ?? [];
      if (token !== connectionGeneration.current || ser.current !== client) { client.disconnect(); return false; }
      updateRemoteAssets(assets);
      setConnected(true);
      established = true;
      reconnection.connected(client.bluetoothDevice ?? { id: "simulation", name: "SER simulado" });
      if (client.bluetoothDevice) setPreviousSer(client.bluetoothDevice);
      const running = reply.execution?.status === "running";
      setRunExecuting(running);
      setExecutionId(running ? reply.execution?.id ?? null : null);
      executionStartedAt.current = running ? Date.now() : 0;
      currentProgramId.current = running ? reply.execution?.program_id ?? null : null;
      setExecutionError("");
      setNotice("Dispositivo conectado");
      addLog(running
        ? `SER conectado; execução ${reply.execution?.id ?? "?"} já está em andamento`
        : "SER conectado", "success");
      // Completion may arrive after the handshake snapshot but before asset.list
      // resolves. Reconcile it after adopting the execution, not before setup.
      const terminal = executionUpdates.latest;
      if (running && terminal && terminal.execution_id === reply.execution?.id) {
        completeExecution(terminal.type.replace("execution.", ""), terminal.execution_id, terminal.program_id, terminal.message);
      }
      return true;
    } catch (error) {
      if (ser.current === client) ser.current = null;
      client.disconnect();
      if (token !== connectionGeneration.current) return false;
      pin.finish(null);
      if (error instanceof Error && error.name === "NotFoundError") {
        setNotice("");
        addLog("Seleção de dispositivo cancelada");
        return false;
      }
      const message = error instanceof Error ? error.message : "Falha ao conectar";
      setNotice(message);
      if (!recoveryDevice) setLogOpen(true);
      addLog(`Falha ao conectar: ${message}`, "error");
      return false;
    } finally {
      if (token === connectionGeneration.current) setConnecting(false);
    }
  }

  async function executeSer() {
    if (!connected || !ser.current || executing || missing.length || executionBlockingReason) return;
    if (programIssue) {
      setNotice(`Não é possível executar: ${programIssue}`);
      addLog(`Execução bloqueada: ${programIssue}`, "error");
      setLogOpen(true);
      return;
    }
    setRunExecuting(true);
    setExecutionId(null);
    currentProgramId.current = null;
    setExecutionError("");
    addLog("Preparando programa");
    const controller = new AbortController();
    transfer.current = controller;
    try {
      const snapshot = capture.current?.();
      const program = serProgram(snapshot?.workspace ?? document.workspace, document.visionMode);
      addLog(`Programa montado: ${program.operations?.length ?? program.events?.length ?? 0} operação(ões)`);
      if (program.module_resources?.length) {
        if (!deviceKey) throw Error("Atualize o SER para habilitar o mapeamento de módulos.");
        const latest = serModules;
        const issues = bindingIssues(program.module_resources, bindings, latest);
        if (issues.length) { setMappingOpen(true); throw Error(issues[0]); }
        program.module_bindings = Object.fromEntries(program.module_resources.map(resource => [resource.id, bindings[resource.id]]));
        program.module_inventory = inventoryFingerprint(latest);
      }
      const channels = new Set<string>();
      function collectInputs(value: unknown) {
        if (!value || typeof value !== "object") return;
        const item = value as Record<string, unknown>;
        if (item.operation === "data.read" && typeof item.channel === "string" && /^[A-Za-z0-9_.-]{1,32}$/.test(item.channel)) channels.add(item.channel);
        Object.values(item).forEach(collectInputs);
      }
      collectInputs(program);
      setInputChannels([...channels]);
      const references = new Map<string, SerAsset["kind"]>();
      function collectMedia(value: unknown) {
        if (!value || typeof value !== "object") return;
        const item = value as Record<string, unknown>;
        const kind = item.operation === "display.show_image" ? "images" :
          item.operation === "display.play_video" ? "videos" : item.operation === "audio.play" ? "audio" : null;
        if (kind && typeof item.file === "string") references.set(item.file, kind);
        Object.values(item).forEach(collectMedia);
      }
      collectMedia(program);
      const before = references.size ? (await ser.current.command("asset.list", {})).assets ?? [] : [];
      const pending = (document.assets ?? []).filter(asset => {
        const kind = references.get(asset.name);
        return kind && !before.some(item => item.name === asset.name && item.kind === kind);
      });
      if (pending.length) addLog(`Enviando ${pending.length} arquivo(s) ao SER`);
      await sendSerAssets(ser.current, pending, setNotice, controller.signal);
      const available = pending.length ? (await ser.current.command("asset.list", {})).assets ?? [] : before;
      updateRemoteAssets(available);
      const selected = [...references].map(([name, kind]) => {
        const asset = available.find(item => item.name === name && item.kind === kind);
        if (!asset) throw Error(`Arquivo ${name || "não selecionado"} indisponível para ${kind === "images" ? "imagem" : kind === "videos" ? "vídeo" : "áudio"}.`);
        return { name: asset.name, sha256: asset.sha256 };
      });
      addLog("Enviando programa ao SER");
      const accepted = await ser.current.command("program.upload", { ...ser.current.prepareProgram(program),
        assets: selected });
      currentProgramId.current = accepted.program_id ?? null;
      addLog(`Programa recebido pelo SER (id ${accepted.program_id ?? "?"})`, "success");
      setNotice("Programa recebido; iniciando execução");
      addLog("Enviando ordem de início ao SER");
      controller.signal.throwIfAborted();
      const started = await ser.current.command("program.start", { program_id: accepted.program_id });
      if (executingRef.current) {
        setExecutionId(started.execution_id ?? null);
        executionStartedAt.current = Date.now();
        addLog(`Execução ${started.execution_id ?? "?"} iniciada no SER`, "success");
        setNotice("Executando no SER");
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Falha de execução";
      setNotice(message);
      setExecutionError(message);
      addLog(`Falha ao executar: ${message}`, "error");
      setRunExecuting(false);
      executionId.current = null;
      currentProgramId.current = null;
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

  const saveDeviceProject = async (project: Parameters<typeof saveSerProject>[1]) => {
    if (!ser.current || !connected) throw Error("Reconecte o SER para salvar no mesmo dispositivo.");
    return saveSerProject(ser.current, project);
  };
  const saveOpenedDocument = (id: string, name?: string, close = false) => {
    const item = session.documents.find(item => item.id === id);
    return item?.origin === "device"
      ? session.saveDocument(id, name, close, saveDeviceProject, "device")
      : session.saveDocument(id, name, close);
  };
  const requestSave = async (id = document.id) => {
    capture.current?.();
    setNotice("");
    const target = session.documents.find(item => item.id === id);
    if (!target) return;
    if (id !== document.id) session.selectDocument(id);
    if (!target.saved) {
      setLibraryMode("save");
      return;
    }
    try {
      await saveOpenedDocument(id);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Não foi possível salvar o projeto.");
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

  function stopSer() {
    transfer.current?.abort(new Error("Envio interrompido"));
    addLog("Parada solicitada"); setNotice("Parando execução");
    void ser.current?.command("program.stop", {}).catch(error => {
      const message=String(error); setNotice(message); addLog(`Falha ao parar: ${message}`, "error");
    });
  }

  return (
    <main className="flex h-dvh flex-col overflow-hidden bg-background text-foreground">
      <header className="border-b border-border bg-card px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-2 shrink-0"><img src={robotvasfLogo} alt="RobotVASF" className="h-10 w-auto" /></h1>
          <AppMenu
            disabled={busy || !ready}
            theme={theme}
            pending={{ modules: missing, vision: visionBlockingReason ?? undefined, program: programIssue ?? undefined, storage: pendingNotice(session.message) }}
            onVision={() => beforeAction(() => setVisionOpen(true))}
            onStorage={() => setStorageOpen(true)}
            device={{
              connected, connecting, executing,
              connectionIssue: notice !== session.message && !executionError ? pendingNotice(notice) : undefined,
              executionIssue: executionError || undefined,
              executeDisabledReason,
              onDisconnect: disconnectSer,
              onChooseDevice: () => void connectSer(true, true),
              onCancelReconnect: disconnectSer,
              canExecute: ready && !busy && connected && !executing && missing.length === 0 && !executionBlockingReason,
              onSettings: () => setDeviceDialog("settings"),
              onInfo: () => setDeviceDialog("info"),
              onManageFiles: () => setLibraryMode("manage"),
              hasInputs: inputChannels.length > 0,
              onInputs: () => setInputsOpen(true),
              onShowLog: () => setLogOpen(true),
              onConnect: () => void connectSer(),
              reconnecting: reconnection.reconnecting,
              onExecute: () => void executeSer(),
              onStop: stopSer,
            }}
            onNew={() => beforeAction(session.createDocument)}
            onOpen={() => beforeAction(() => setLibraryMode("open"))}
            onSave={() => void requestSave()}
            onSaveElsewhere={() => beforeAction(() => setLibraryMode("save"))}
            onMapModules={() => beforeAction(() => setMappingOpen(true))}
            onShowCode={() => beforeAction(() => setShowCode(true))}
            onHelp={() => setHelpOpen(true)}
            onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
          />
          <span role="status" className="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
            <span aria-hidden="true" className={`size-2 rounded-full ${connected ? "bg-emerald-500" : connecting ? "bg-amber-500" : "bg-muted-foreground"}`} />
            {connected ? "SER conectado" : connecting ? "Conectando ao SER" : "SER desconectado"}
          </span>
        </div>
      </header>
      {executionError && (
        <div role="alert" className="flex flex-wrap items-center gap-2 border-b border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          <strong>Falha na execução:</strong>
          <span className="min-w-0 break-words">{executionError}</span>
          <button type="button" className="rounded border border-destructive/40 px-2 py-0.5 text-xs"
            onClick={() => setLogOpen(true)}>Ver log</button>
        </div>
      )}
      <section className="isolate flex min-h-0 flex-1 flex-col" aria-label="Editor da aba ativa">
        <div
          className="grid min-w-0 shrink-0 items-stretch"
          style={{ gridTemplateColumns: `min(${paletteWidth}px, 100%) minmax(0, 1fr)` }}
        >
          <div className="flex min-w-0 items-center gap-2 overflow-hidden border-b border-border bg-card px-2 py-1.5 text-xs font-medium text-muted-foreground">
            <label className="flex min-w-0 flex-1 items-center gap-1.5">
              <span className="shrink-0">Visão</span>
              <select
                aria-label="Modo de visão"
                title={VISION_MODES.map(mode => visionModeChangeReason(document.workspace, mode.id)).filter(Boolean).join("\n")}
                disabled={busy || !ready}
                value={document.visionMode}
                onChange={(event) => {
                  const next = event.target.value as VisionMode;
                  beforeAction(() => session.updateVisionMode(document.id, next));
                }}
                className="min-w-0 flex-1 truncate rounded border border-border bg-background px-1.5 py-0.5 text-xs text-foreground"
              >
                {VISION_MODES.map((mode) => (
                  <option key={mode.id} value={mode.id} disabled={Boolean(visionModeChangeReason(document.workspace, mode.id))} title={visionModeChangeReason(document.workspace, mode.id)}>
                    {mode.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <ProjectTabs
            documents={session.documents}
            selectedId={document.id}
            disabled={busy || !ready}
            onSelect={(id) => beforeAction(() => session.selectDocument(id))}
            onNew={() => beforeAction(session.createDocument)}
            onSave={id => void requestSave(id)}
            onClose={requestClose}
            onRename={(id, name) => session.renameDocument(id, name, session.documents.find(item => item.id === id)?.origin === "device" ? saveDeviceProject : undefined)}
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
              executing={executing}
              onStop={stopSer}
              executeDisabled={!connected || (!executing && (missing.length > 0 || Boolean(executionBlockingReason)))}
              executeDisabledReason={executeDisabledReason}
              onExecute={() => void executeSer()}
            />
          ) : (
            <p role="status" className="p-4 text-sm text-muted-foreground">
              Carregando projetos locais
            </p>
          )}
        </div>
      </section>
      {mappingOpen && <ModuleMappingDialog workspace={document.workspace} resources={resources} bindings={bindings} modules={serModules}
        nativeDevices={live.info?.native_devices} connected={connected} running={executing} onClose={() => setMappingOpen(false)} onApply={(items, associations) => {
          const snapshot = capture.current?.();
          const workspace = snapshot?.id === document.id ? snapshot.workspace : document.workspace;
          session.updateWorkspace(document.id, snapshot?.code ?? document.code, { ...workspace, moduleResources: { version: 1, key: mappingKey, items } });
          if (deviceKey) writeBindings(mappingKey, deviceKey, associations);
          setBindings(associations);
          setMappingOpen(false);
        }} />}
      {deviceDialog && ser.current && <SerDeviceDialog client={ser.current} mode={deviceDialog}
        onClose={() => setDeviceDialog(null)} />}
      {inputsOpen && <SerDataDialog channels={inputChannels} onClose={() => setInputsOpen(false)} onSend={async (channel, value) => {
        if (!ser.current || executionId.current === null || !executing || !inputChannels.includes(channel)) throw Error("Programa sem entrada ativa");
        await ser.current.sendInput(executionId.current, channel, value);
      }} />}
      {pin.open && <SerPinDialog onConfirm={pin.finish} onCancel={() => pin.finish(null)} />}
      {libraryMode && (
        <ProjectFileDialog
          key={libraryMode}
          mode={libraryMode}
          name={document.name}
          projects={session.projects}
          busy={busy}
          device={connected ? ser.current : null}
          onClose={() => setLibraryMode(null)}
          onOpen={(project, origin) => beforeAction(() => session.openProject(project, origin))}
          onSave={(name) => session.saveDocument(document.id, name)}
          onSaveDevice={async name => {
            capture.current?.();
            const result = await session.saveDocument(document.id, name, false, saveDeviceProject, "device");
            setNotice("Programa salvo no dispositivo");
            return result;
          }}
          onDeviceAssetsChanged={async () => {
            if (ser.current && connected) updateRemoteAssets((await ser.current.command("asset.list", {})).assets ?? []);
          }}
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
          onSave={(name) => saveOpenedDocument(pendingClose.id, name, true)}
        />
      )}
      {visionOpen && <VisionSettingsDialog mode={document.visionMode} workspace={document.workspace} reason={visionBlockingReason ?? undefined} suggested={visionAnalysis.suggestedMode}
        onClose={() => setVisionOpen(false)} onApply={mode => { beforeAction(() => session.updateVisionMode(document.id, mode)); setVisionOpen(false); }} />}
      {storageOpen && <StorageStatusDialog reason={pendingNotice(session.message)} onClose={() => setStorageOpen(false)} onSave={() => { setStorageOpen(false); void requestSave(); }} />}
      <HelpDialog open={helpOpen} onOpenChange={setHelpOpen} />
      <CodeDialog
        code={document.code}
        issue={programIssue ?? undefined}
        name={document.name}
        open={showCode}
        onOpenChange={setShowCode}
      />
      <ExecutionLogDialog entries={executionLog} open={logOpen} onOpenChange={setLogOpen} />
    </main>
  );
}
