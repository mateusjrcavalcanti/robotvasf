import { Activity, Settings, Wifi, Volume2, Tag, Check } from "lucide-react";
import { useSerState } from "../hooks/use-ser-state";
import { modulePreferences, setModulePreferences, type ModulePreferences } from "./blockly/module-options";
import { moduleIconUrl, resourceIconUrl } from "./blockly/module-icons";
import { useState, type ReactNode } from "react";
import { Dialog, DialogContent, DialogFooter, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { visionModeLabel, type VisionMode } from "../lib/vision";
import type { NativeDeviceStatus, SerAudioCapture, SerCameraDetection, SerCameraPreview, SerClient, SerInfo, SerReading, Reply } from "../lib/ser-client";

function ModulePreferencesForm({ module }: { module: SerInfo["modules"][number] }) {
  const [preferences, setPreferences] = useState(() => modulePreferences(module.address));
  function change(next: ModulePreferences) {
    setPreferences(next);
    setModulePreferences(module.address, next);
  }
  const fields: { key: "stepsPerTurn" | "servoLeft" | "servoCenter" | "servoRight"; label: string; max: number; fallback: number }[] =
    module.capabilities.includes("motor_de_passo")
      ? [{ key: "stepsPerTurn", label: "Meios-passos para uma volta", max: 20000, fallback: 4096 }]
      : module.capabilities.includes("servomotor") ? [
        { key: "servoLeft", label: "Esquerda (°)", max: 180, fallback: 0 },
        { key: "servoCenter", label: "Centro (°)", max: 180, fallback: 90 },
        { key: "servoRight", label: "Direita (°)", max: 180, fallback: 180 },
      ] : [];
  if (!fields.length) return null;
  return <details className="mt-2 rounded-md border border-border/70 bg-background/50 p-2 text-xs">
    <summary className="cursor-pointer font-medium text-muted-foreground">Calibração</summary>
    {fields.map(({ key, label, max, fallback }) => <label key={key} className="mt-2 block">{label}
      <Input type="number" min={key === "stepsPerTurn" ? 1 : 0} max={max} step={1}
        defaultValue={preferences[key] ?? fallback}
        onBlur={event => {
          const value = event.target.valueAsNumber;
          if (Number.isInteger(value) && event.target.validity.valid) change({ ...preferences, [key]: value });
          else event.target.value = String(preferences[key] ?? fallback);
        }} />
    </label>)}
  </details>;
}

function ResourceCard({ icon, title, badge, status, children }: {
  icon: string;
  title: string;
  badge?: string;
  status?: NativeDeviceStatus;
  children: ReactNode;
}) {
  return (
    <div className={`rounded-lg border bg-card/60 p-3 ${status?.available === false ? "border-destructive/60" : "border-border"}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <img src={icon} alt="" className="size-6 shrink-0" />
          <span className={`font-medium ${status?.available === false ? "text-destructive" : "text-foreground"}`}>{title}</span>
        </div>
        {(badge || status?.available === false || status?.available === null) && (
          <span className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground">
            {status?.available === false ? "Indisponível" : status?.available === null ? "Não verificável" : badge}
          </span>
        )}
      </div>
      <div className="mt-2 text-xs text-muted-foreground">{children}</div>
      {status?.detail && <p className={`mt-2 text-xs ${status.available === false ? "text-destructive" : "text-muted-foreground"}`}>{status.detail}</p>}
    </div>
  );
}

function formatModuleReading(module: SerInfo["modules"][number], reading?: SerReading) {
  if (!reading) return <p>Aguardando leitura</p>;
  if (reading.error) return <p className="text-destructive">{reading.error}</p>;
  const values = reading.values ?? {};
  const parts: string[] = [];

  if (module.capabilities.includes("ambiental")) {
    if (typeof values.temperature_c === "number") parts.push(`Temperatura: ${values.temperature_c.toFixed(1)} °C`);
    if (typeof values.humidity_percent === "number") parts.push(`Umidade: ${Math.round(values.humidity_percent)}%`);
    if (typeof values.light_percent === "number") parts.push(`Luz: ${Math.round(values.light_percent)}%`);
  }
  if (module.capabilities.includes("infravermelho") && Array.isArray(values.infrared)) {
    const channels = (values.infrared as boolean[]).map((hit, idx) => `Canal ${idx + 1}: ${hit ? "Detectado" : "Livre"}`);
    parts.push(...channels);
  }
  if (module.capabilities.includes("motor_de_passo")) {
    if (typeof values.step_position === "number") parts.push(`Posição: ${values.step_position} passos`);
    parts.push(values.stepper_running ? "Em movimento" : "Parado");
  }
  if (module.capabilities.includes("servomotor") && typeof values.servo_degrees === "number") {
    parts.push(`Ângulo atual: ${values.servo_degrees}°`);
  }

  return parts.length
    ? <p className="text-foreground">{parts.join(" · ")}</p>
    : <p>Sem leitura disponível</p>;
}

export function SerDeviceDialog({ client, mode, onClose }: {
  client: SerClient; mode: "settings" | "info"; onClose: () => void;
}) {
  const { info, readings, readingTime } = useSerState(client);
  const [diagnosticPage, setDiagnosticPage] = useState("overview");
  const [feedback, setFeedback] = useState("");
  const [networks, setNetworks] = useState<{ ssid: string; signal?: number }[]>([]);
  const [name, setName] = useState(() => info?.settings.hostname ?? "");
  const [volume, setVolume] = useState(() => info?.settings.volume ?? 50);
  const [ssid, setSsid] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [microphoneCapture, setMicrophoneCapture] = useState<SerAudioCapture | null>(null);
  const [microphoneError, setMicrophoneError] = useState("");
  const [testingMicrophone, setTestingMicrophone] = useState(false);
  const [cameraDetections, setCameraDetections] = useState<SerCameraDetection[] | null>(null);
  const [cameraImage, setCameraImage] = useState<SerCameraPreview | null>(null);
  const [cameraError, setCameraError] = useState("");
  const [testingCamera, setTestingCamera] = useState(false);

  async function change(type: string, payload: object) {
    setBusy(true); setError(""); setFeedback("");
    try {
      await client.command(type, payload);
      await client.refreshInfo();
      setFeedback("Configuração aplicada ao dispositivo.");
    } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
    finally { setBusy(false); }
  }

  async function testMicrophone() {
    setTestingMicrophone(true);
    setMicrophoneError("");
    setMicrophoneCapture(null);
    try {
      const reply = await client.command("device.audio.capture", {});
      if (!reply.capture) throw new Error("O SER não retornou os dados da captura");
      setMicrophoneCapture(reply.capture);
    } catch (failure) {
      setMicrophoneError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setTestingMicrophone(false);
    }
  }

  async function testCamera() {
    setTestingCamera(true);
    setCameraError("");
    setCameraDetections(null);
    setCameraImage(null);
    try {
      const reply = await client.command("device.camera.detect", { include_image: true });
      if (!Array.isArray(reply.detections)) throw new Error("O SER não retornou os dados da detecção");
      setCameraDetections(reply.detections);
      setCameraImage(reply.image ?? null);
      if (reply.vision) client.state.accept({ type: "device.changed", info: { vision: reply.vision } });
    } catch (failure) {
      setCameraError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setTestingCamera(false);
    }
  }

  const vision = info?.vision;
  const installedVisionModels = (vision?.installed_modes ?? [])
    .filter(item => item !== "conventional")
    .map(item => visionModeLabel(item as VisionMode));
  const readingAgeWarning = readingTime > 0 && Date.now() / 1000 - readingTime > 20;

  return <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
    <DialogContent
      className={`flex max-h-[85dvh] flex-col overflow-hidden ${mode === "info" ? "w-[min(94vw,72rem)] max-w-[94vw] sm:max-w-[min(94vw,72rem)]" : ""}`}
    >
      <DialogHeader icon={mode === "info" ? Activity : Settings}>
        <DialogTitle>{mode === "info" ? "Diagnóstico do dispositivo" : "Configurações do dispositivo"}</DialogTitle>
        <DialogDescription>{info?.settings.name ?? "Consultando o dispositivo"}</DialogDescription>
      </DialogHeader>
      {mode === "info" && <nav aria-label="Seções do diagnóstico" className="flex shrink-0 flex-wrap gap-1 border-b border-border bg-muted/10 px-5 py-3">
        {[["overview", "Visão geral"], ["native", "Integrados e testes"], ["modules", "Módulos externos"]].map(([id, label]) =>
          <button key={id} type="button" aria-pressed={diagnosticPage === id} className={`spw-menu-trigger ${diagnosticPage === id ? "bg-secondary font-semibold" : "text-muted-foreground"}`} onClick={() => setDiagnosticPage(id)}>{label}</button>)}
      </nav>}
      {mode === "info" ? <div className="min-h-0 flex-1 overflow-y-auto p-5 text-sm" aria-live="polite">
        <section hidden={diagnosticPage !== "overview"} className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Sistema e rede</h3>
          <div className="grid gap-3 rounded-lg border border-border bg-card/60 p-3 sm:grid-cols-3 lg:grid-cols-6">
            <div><span className="text-xs text-muted-foreground">Hostname</span><p className="font-medium">{info?.settings.hostname ?? "—"}</p></div>
            <div><span className="text-xs text-muted-foreground">IP</span><p className="font-medium font-mono">{info?.ip ?? "—"}</p></div>
            <div><span className="text-xs text-muted-foreground">Wi-Fi</span><p className="font-medium">{info?.network.wifi_network?.ssid ?? info?.network.wifi ?? "—"}</p></div>
            <div><span className="text-xs text-muted-foreground">CPU</span><p className="font-medium">{info?.metrics.cpu == null ? "—" : `${Math.round(info.metrics.cpu)}%`}</p></div>
            <div><span className="text-xs text-muted-foreground">Memória</span><p className="font-medium">{info?.metrics.memory == null ? "—" : `${info.metrics.memory}%`}</p></div>
            <div><span className="text-xs text-muted-foreground">Temperatura</span><p className="font-medium">{info?.metrics.temperature == null ? "—" : `${info.metrics.temperature} °C`}</p></div>
          </div>
        </section>

        <section hidden={diagnosticPage !== "native"} className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Integrados ao Pi Zero</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {vision?.available && (
              <ResourceCard
                icon={resourceIconUrl("camera")}
                title="Câmera IA (IMX500)" status={info?.native_devices?.camera}
                badge={vision.loading ? "Carregando" : vision.active_mode ? visionModeLabel(vision.active_mode as VisionMode) : "Em espera"}
              >
                <div className="grid gap-2">
                  <div className="flex flex-wrap gap-1">
                    {installedVisionModels.length ? installedVisionModels.map(label => (
                      <span key={label} className="rounded border border-border bg-background/70 px-1.5 py-0.5 text-[11px] text-foreground">
                        {label}
                      </span>
                    )) : <span>Apenas modo convencional</span>}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>Teste rápido (NanoDet)</span>
                    <Button size="sm" variant="outline" disabled={testingCamera || testingMicrophone || busy} onClick={() => void testCamera()}>
                      {testingCamera ? "Detectando" : "Testar detecção"}
                    </Button>
                  </div>
                  {cameraImage && (
                    <div className="relative aspect-[4/3] w-full overflow-hidden rounded-md border border-border bg-black/80">
                      <img
                        src={`data:${cameraImage.mime};base64,${cameraImage.data}`}
                        alt="Captura da câmera IA"
                        className="block h-full w-full object-contain"
                      />
                      <div className="pointer-events-none absolute inset-0">
                        {(cameraDetections ?? []).map((item, idx) => item.box ? (
                          <div
                            key={idx}
                            className="absolute rounded-sm border-2 border-[#009688]"
                            style={{
                              left: `${item.box.x}%`,
                              top: `${item.box.y}%`,
                              width: `${item.box.width}%`,
                              height: `${item.box.height}%`,
                            }}
                          >
                            <span className="absolute left-0 top-0 max-w-full truncate rounded-br bg-[#009688]/90 px-1 py-0.5 text-[10px] font-medium leading-none text-white">
                              {item.label} {item.confidence}%
                            </span>
                          </div>
                        ) : null)}
                      </div>
                    </div>
                  )}
                  {cameraDetections && (
                    cameraDetections.length ? (
                      <ul role="status" className="grid gap-1 text-foreground">
                        {cameraDetections.map((item, idx) => (
                          <li key={idx} className="flex items-center justify-between gap-2 rounded bg-background/60 px-2 py-1">
                            <span className="font-medium">{item.label}</span>
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {item.confidence}% · ({item.x}%, {item.y}%)
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : <p role="status">Nenhum objeto detectado.</p>
                  )}
                  {cameraError && <p role="alert" className="text-destructive">{cameraError}</p>}
                </div>
              </ResourceCard>
            )}
            {info?.orientation && (
              <ResourceCard icon={resourceIconUrl("gyroscope")} title="Giroscópio / IMU (BNO055)" status={info?.native_devices?.imu} badge="I²C">
                <p className="text-foreground">
                  Rolagem: {info.orientation.roll_deg.toFixed(1)}° · Inclinação: {info.orientation.pitch_deg.toFixed(1)}°
                </p>
                <p>Acel.: {info.orientation.acceleration_m_s2.map(value => value.toFixed(2)).join(" · ")} m/s²</p>
                <p>Giro: {info.orientation.gyroscope_deg_s.map(value => value.toFixed(2)).join(" · ")} °/s</p>
              </ResourceCard>
            )}
            {info && !vision?.available && <ResourceCard icon={resourceIconUrl("camera")} title="Câmera" status={info?.native_devices?.camera} badge="Indisponível"><p>{vision?.error ?? "Câmera indisponível no estado atual."}</p></ResourceCard>}
            {info?.orientation_error && <ResourceCard icon={resourceIconUrl("gyroscope")} title="Giroscópio / IMU" status={info?.native_devices?.imu} badge="Indisponível"><p className="text-destructive">{info.orientation_error}</p></ResourceCard>}
            <ResourceCard icon={resourceIconUrl("microphone")} title="Microfone (INMP441)" status={info?.native_devices?.microphone} badge={info?.native_devices?.microphone?.available === false ? "Indisponível" : "I²S"}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>Captura de teste de 2 s (sem reprodução).</span>
                <Button size="sm" variant="outline" disabled={testingMicrophone || testingCamera || busy || info?.native_devices?.microphone?.available === false} onClick={() => void testMicrophone()}>
                  {testingMicrophone ? "Capturando" : "Testar"}
                </Button>
              </div>
              {microphoneCapture && <p role="status" className="mt-1.5 text-foreground">
                {microphoneCapture.samples > 0
                  ? `${microphoneCapture.samples} amostras (${microphoneCapture.sample_rate / 1000} kHz) · pico PCM16: ${microphoneCapture.peak}${microphoneCapture.peak > 0 ? " (com sinal)" : " (silêncio)"}`
                  : "Nenhuma amostra capturada"}
              </p>}
              {microphoneError && <p role="alert" className="mt-1.5 text-destructive">{microphoneError}</p>}
            </ResourceCard>
            <ResourceCard icon={resourceIconUrl("speaker")} title="Alto-falante" status={info?.native_devices?.speaker} badge={info?.native_devices?.speaker?.available === false ? "Indisponível" : "I²S"}>
              <p className="text-foreground">
                Volume atual: {info?.settings.volume == null ? "Controle indisponível" : `${info.settings.volume}%`}
              </p>
            </ResourceCard>
            <ResourceCard icon={resourceIconUrl("display")} title="Tela local" status={info?.native_devices?.display} badge="800×480">
              <p className="text-foreground">Interface do SER ativa para texto, imagem e vídeo.</p>
            </ResourceCard>
          </div>
        </section>

        <section hidden={diagnosticPage !== "modules"} className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Módulos externos (SPI) conectados
            </h3>
            {info?.modules.length ? (
              <span className="text-[11px] text-muted-foreground">
                {readingTime
                  ? `Amostra de ${new Date(readingTime * 1000).toLocaleTimeString("pt-BR")}${readingAgeWarning ? " (antiga)" : ""}`
                  : "Aguardando amostras"}
              </span>
            ) : null}
          </div>
          {info?.modules.length ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {info.modules.map(module => {
                const icon = moduleIconUrl(module.capabilities) ?? resourceIconUrl("data");
                const reading = readings.find(item => item.address === module.address);
                return (
                  <ResourceCard
                    key={module.address}
                    icon={icon}
                    title={module.name}
                    badge={`0x${module.address.toString(16).padStart(2, "0")}`}
                  >
                    {formatModuleReading(module, reading)}
                    <ModulePreferencesForm module={module} />
                  </ResourceCard>
                );
              })}
            </div>
          ) : (
            <p className="rounded-lg border border-dashed border-border p-3 text-xs text-muted-foreground">
              Nenhum módulo externo conectado.
            </p>
          )}
        </section>
      </div> : <div className="grid min-h-0 flex-1 gap-4 overflow-y-auto p-5 text-sm">
        <form className="spw-dialog-card grid gap-3" onSubmit={event => { event.preventDefault(); void change("device.name", { value: name }); }}>
          <h3 className="flex items-center gap-2 font-semibold"><Tag className="size-4 text-primary" />Identificação</h3>
          <label>Nome do dispositivo<Input value={name} maxLength={16} pattern="[a-z0-9]([a-z0-9-]*[a-z0-9])?" onChange={event => setName(event.target.value)} required /></label>
          <Button disabled={busy}><Check />Aplicar identificação</Button>
          <p className="text-muted-foreground">O novo nome Bluetooth pode exigir reconexão.</p>
        </form>
        <form className="spw-dialog-card grid gap-3" onSubmit={event => { event.preventDefault(); void change("device.volume", { value: volume }); }}>
          <h3 className="flex items-center gap-2 font-semibold"><Volume2 className="size-4 text-primary" />Áudio</h3>
          <label>Volume: {volume}%<Input type="range" min={0} max={100} value={volume} onChange={event => setVolume(Number(event.target.value))} /></label>
          <Button disabled={busy}><Check />Aplicar volume</Button>
        </form>
        <div className="spw-dialog-card grid gap-3">
          <h3 className="flex items-center gap-2 font-semibold"><Wifi className="size-4 text-primary" />Rede Wi-Fi</h3>
          <Button variant="outline" disabled={busy} onClick={async () => {
            try { setNetworks((await client.command("wifi.scan", {})).networks ?? []); } catch (failure) { setError(String(failure)); }
          }}>Procurar redes Wi-Fi</Button>
          {networks.map(network => <button key={network.ssid} type="button" className="text-left underline" onClick={() => setSsid(network.ssid)}>{network.ssid} ({network.signal ?? "—"}%)</button>)}
          <form className="spw-dialog-card grid gap-3" onSubmit={event => { event.preventDefault(); void change("wifi.connect", { ssid, password }); setPassword(""); }}>
            <label>Rede<Input value={ssid} maxLength={32} onChange={event => setSsid(event.target.value)} required /></label>
            <label>Senha<Input type="password" value={password} maxLength={64} onChange={event => setPassword(event.target.value)} /></label>
            <Button disabled={busy}>Conectar Wi-Fi</Button>
          </form>
          <Button variant="outline" disabled={busy} onClick={() => void change("wifi.disconnect", {})}>Desconectar Wi-Fi</Button>
        </div>
      </div>}
      {feedback && <p role="status" className="shrink-0 border-t border-border px-5 py-3 text-sm text-emerald-600 dark:text-emerald-400">{feedback}</p>}
      {error && <p role="alert" className="shrink-0 border-t border-border px-5 py-3 text-sm text-destructive">{error}</p>}
      <DialogFooter>
        {mode === "settings" && <p className="mr-auto self-center text-xs text-muted-foreground">Aplique as alterações em cada seção.</p>}
        <Button variant="outline" onClick={onClose}>Fechar</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>;
}
