import { useEffect, useState } from "react";
import { AudioLines, Camera, Check, Compass, LoaderCircle, Mic, ScanSearch, Speaker } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { PageControls, PagedText, usePagedItems } from "./kiosk/pagination";
import { FeedbackDialog } from "./kiosk/feedback-dialog";
import { ImuSimulationDialog } from "./ImuSimulationDialog";

const labels: Record<string, string> = {
  heading_deg: "Direção (°)", roll_deg: "Rolagem (°)", pitch_deg: "Inclinação (°)",
  calibration: "Calibração", acceleration_m_s2: "Aceleração (m/s²)",
  gyroscope_deg_s: "Velocidade angular (°/s)", samples: "Amostras", peak: "Pico do sinal",
  playback: "Saída de áudio", capture: "Entrada de áudio", available: "Disponível",
  detail: "Detalhes", model: "Modelo", simulated: "Simulado", firmware: "Firmware",
  kernel_driver: "Driver", rpicam: "Captura", device: "Dispositivo",
  device_present: "Dispositivo presente", model_configured: "Modelo configurado",
  detections: "Objetos detectados", class_id: "Classe", confidence: "Confiança",
  box: "Posição", width: "Largura", height: "Altura", result: "Resultado",
};

function resultRows(value: unknown, path = ""): { label: string; value: string }[] {
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value);
    if (!entries.length) return [{ label: path, value: "Nenhum" }];
    if (Array.isArray(value) && value.every(item => typeof item === "number"))
      return [{ label: path, value: value.join(" · ") }];
    return entries.flatMap(([key, item]) => resultRows(item, [path, labels[key] ?? key].filter(Boolean).join(" › ")));
  }
  return [{ label: path, value: value === null || value === undefined ? "—" : typeof value === "boolean" ? value ? "Sim" : "Não" : String(value) }];
}

function ResultRows({ value }: { value: unknown }) {
  const paging = usePagedItems(resultRows(value), 3);
  const [detail, setDetail] = useState<string | null>(null);
  return <div className="flex min-h-0 flex-1 flex-col justify-between gap-1">
    <dl className="grid gap-1">
      {paging.items.map((row, index) => <div key={index}>
        <dt className="sr-only">{row.label}</dt>
        <dd>
        <button type="button" onClick={() => setDetail(row.label + "\n" + row.value)}
          aria-label={row.label + ": " + row.value}
          className="grid h-10 w-full grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] items-center gap-2 rounded-lg bg-secondary/40 px-2 text-left text-xs">
          <span className="truncate text-muted-foreground">{row.label}</span>
          <span className="min-w-0 truncate">{row.value.length > 45 ? "Ver detalhes ›" : row.value}</span>
        </button>
        </dd>
      </div>)}
    </dl>
    <PageControls {...paging} label="Resultados" />
    <FeedbackDialog title="Detalhes do resultado" message={detail} onClose={() => setDetail(null)} />
  </div>;
}

type TestAction = { label: string; path?: string; method?: string; icon: LucideIcon; capture?: boolean };
const groups: { title: string; description: string; icon: LucideIcon; actions: TestAction[] }[] = [
  { title: "Orientação", description: "IMU · BNO055", icon: Compass,
    actions: [{ label: "Ler orientação", path: "/api/pi/orientation", icon: Compass }] },
  { title: "Áudio", description: "Microfone e alto-falante", icon: AudioLines,
    actions: [
      { label: "Verificar áudio", path: "/api/pi/audio", icon: AudioLines },
      { label: "Tocar tom", path: "/api/pi/audio/tone", method: "POST", icon: Speaker },
      { label: "Gravar 2 segundos", path: "/api/pi/audio/capture", method: "POST", icon: Mic },
    ] },
  { title: "Câmera", description: "Imagem e detecção de objetos", icon: Camera,
    actions: [
      { label: "Verificar câmera", path: "/api/pi/camera", icon: Camera },
      { label: "Capturar imagem", capture: true, icon: Camera },
      { label: "Detectar objetos", path: "/api/pi/camera/detect", method: "POST", icon: ScanSearch },
    ] },
];

export function PiPanel({ simulated = false }: { simulated?: boolean }) {
  const [simulationOpen, setSimulationOpen] = useState(false);
  const [group, setGroup] = useState(0);
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState("");
  const [active, setActive] = useState("");
  const [busy, setBusy] = useState(false);
  const [photo, setPhoto] = useState<string | null>(null);
  useEffect(() => () => { if (photo) URL.revokeObjectURL(photo); }, [photo]);

  async function test(action: TestAction) {
    if (busy) return;
    setBusy(true); setActive(action.label); setError(""); setResult(null); setPhoto(null);
    try {
      const response = await fetch(action.capture ? "/api/pi/camera/capture" : action.path!, { method: action.method ?? "GET" });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(typeof payload.detail === "string" ? payload.detail : "Recurso indisponível");
      }
      if (action.capture) setPhoto(URL.createObjectURL(await response.blob()));
      else {
        const payload = await response.json();
        setResult(action.path?.endsWith("/tone") ? { result: "Tom enviado ao alto-falante" } : payload);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha no teste");
    } finally { setBusy(false); }
  }

  const selected = groups[group];
  return <section className="flex min-h-0 flex-1 flex-col gap-2" aria-label="Testes dos recursos nativos">
    <div role="tablist" aria-label="Recursos do Raspberry Pi" className="grid h-9 shrink-0 grid-cols-3 gap-2">
      {groups.map(({ title, icon: Icon }, index) => <button key={title} type="button" role="tab" aria-selected={group === index}
        disabled={busy} onClick={() => { setGroup(index); setResult(null); setPhoto(null); setActive(""); setError(""); }}
        className={"flex items-center justify-center gap-2 rounded-xl border text-xs font-medium disabled:opacity-50 " +
          (group === index ? "border-primary bg-primary/15 text-primary" : "border-border bg-card")}>
        <Icon className="size-4" aria-hidden />{title}
      </button>)}
    </div>
    <div className="grid min-h-0 flex-1 grid-cols-[180px_minmax(0,1fr)] gap-2">
      <section className="rounded-2xl border border-border bg-card p-2">
        <h3 className="text-sm font-semibold">{selected.title}</h3>
        <p className="mb-3 text-[11px] text-muted-foreground">{selected.description}</p>
        <div className="grid gap-2">
          {simulated && group === 0 && <button className="h-11 rounded-xl border border-info/30 bg-info/10 text-xs" onClick={() => setSimulationOpen(true)}>Simular valores da IMU</button>}
          {selected.actions.map(action => <button key={action.label} type="button" disabled={busy} onClick={() => void test(action)}
            className="flex h-11 items-center gap-2 rounded-xl border border-border bg-secondary/40 px-2 text-left text-xs font-medium transition active:scale-95 disabled:opacity-40">
            {busy && active === action.label ? <LoaderCircle className="size-4 shrink-0 animate-spin text-info" aria-hidden /> : <action.icon className="size-4 shrink-0 text-info" aria-hidden />}
            {action.label}
          </button>)}
        </div>
      </section>
      <section className="flex min-h-0 flex-col gap-2 rounded-2xl border border-border bg-card p-2">
        <h3 className="flex h-6 shrink-0 items-center gap-2 text-xs font-semibold">
          {busy ? <LoaderCircle className="size-4 animate-spin text-info" aria-hidden /> : active && !error ? <Check className="size-4 text-ok" aria-hidden /> : <selected.icon className="size-4 text-info" aria-hidden />}
          {active || "Resultado do teste"}
        </h3>
        {busy && <p role="status" className="text-xs text-muted-foreground">Aguardando resposta do dispositivo…</p>}
        {error && <div role="alert" className="text-err"><PagedText key={error} text={error} /></div>}
        {photo && <div className="relative min-h-0 flex-1"><img src={photo} alt="Captura da câmera do SER" className="absolute inset-0 h-full w-full rounded-xl object-contain" /></div>}
        {result !== null && <ResultRows value={result} />}
        {!active && <p className="my-auto text-center text-xs text-muted-foreground">Selecione um teste ao lado.</p>}
      </section>
    </div>
    {simulationOpen && <ImuSimulationDialog onClose={() => setSimulationOpen(false)} />}
  </section>;
}
