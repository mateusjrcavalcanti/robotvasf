import { useState } from "react";
import { Boxes, ChevronRight, Droplets, Lightbulb, LoaderCircle, Radio, RefreshCw, RotateCw, Square, Thermometer, Unplug } from "lucide-react";
import { MetricTile, ScreenHeader, StatusPill } from "./kiosk/ui";
import { PageControls, usePagedItems } from "./kiosk/pagination";
import { FeedbackDialog } from "./kiosk/feedback-dialog";
import { ModuleSimulationDialog } from "./ModuleSimulationDialog";
import { ModuleValuesDialog } from "./ModuleValuesDialog";

import { readSer, type ModuleReadings, type SerModule } from "../lib/ser-api";

const addressLabel = (address: number) => "0x" + address.toString(16).padStart(2, "0").toUpperCase();

export function ModulePanel({ modules, simulated = false, onBack }: { modules: SerModule[]; simulated?: boolean; onBack: () => void }) {
  const [reading, setReading] = useState<{ module: SerModule; values: ModuleReadings } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [steps, setSteps] = useState(32);
  const [degrees, setDegrees] = useState(90);
  const [changing, setChanging] = useState<number | null>(null);
  const [simulationOpen, setSimulationOpen] = useState(false);
  const [valuesOpen, setValuesOpen] = useState(false);

  async function stop() {
    if (!reading) return;
    try {
      const response = await fetch(`/api/modules/${reading.module.address}/action`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "stepper.stop" }),
      });
      if (!response.ok) throw new Error("Não foi possível parar o motor");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha ao parar");
    }
  }

  async function act(action: string, value = 0) {
    if (!reading || busy) return;
    setBusy(true);
    setError(null);
    try {
      const response = await fetch(`/api/modules/${reading.module.address}/action`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, value }),
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(typeof payload.detail === "string" ? payload.detail : "Módulo rejeitou a ação");
      }
      await inspect(reading.module);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha no módulo");
    } finally { setBusy(false); }
  }

  async function inspect(module: SerModule) {
    setBusy(true);
    setError(null);
    try {
      const values = await readSer<ModuleReadings>(`/api/modules/${module.address}/readings`);
      setReading({ module, values });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Não foi possível consultar o módulo.");
    } finally { setBusy(false); }
  }

  async function toggle(address: number, present: boolean) {
    setChanging(address); setError(null);
    try {
      const response = await fetch('/api/simulation/modules/' + address, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ present }),
      });
      if (!response.ok) throw new Error("Não foi possível alterar a presença do módulo");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Falha na simulação");
    } finally { setChanging(null); }
  }

  const paging = usePagedItems(modules, 2);
  const selected = reading && modules.find(module => module.address === reading.module.address);
  const controlClass = "h-10 rounded-xl border border-border bg-secondary/60 px-3 text-sm transition active:scale-95 disabled:opacity-40 disabled:pointer-events-none";
  return (
    <section className="ser-original-screen flex flex-col">
      <ScreenHeader title="Módulos" subtitle="Sensores e atuadores conectados ao SER" icon={Boxes} onBack={onBack}
        action={<StatusPill level={modules.length ? "ok" : "idle"} label={modules.length + (modules.length === 1 ? " disponível" : " disponíveis")} />} />
      <div className="grid min-h-0 flex-1 grid-cols-[176px_minmax(0,1fr)] gap-2 p-2">
        <aside className="flex min-h-0 flex-col gap-2">
          <div className="rounded-2xl border border-border bg-card p-2">
            <h2 className="mb-2 text-xs font-medium text-muted-foreground">Dispositivos disponíveis</h2>
            <div className="grid gap-2">
              {paging.items.map(module => (
                <button key={module.address} type="button" disabled={busy}
                  aria-pressed={selected?.address === module.address} onClick={() => void inspect(module)}
                  className={"flex min-h-12 items-center gap-2 rounded-xl border p-1.5 text-left transition active:scale-95 disabled:opacity-50 " +
                    (selected?.address === module.address ? "border-primary bg-primary/10" : "border-border bg-secondary/40")}>
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-ok/15 text-ok"><Boxes className="size-5" aria-hidden /></span>
                  <span className="min-w-0 flex-1 text-xs leading-4"><span className="block truncate text-sm font-semibold">{module.name}</span>
                    <span className="block font-mono text-xs text-muted-foreground">{addressLabel(module.address)}</span></span>
                  <ChevronRight className="size-4 text-muted-foreground" aria-hidden />
                </button>
              ))}
              {!modules.length && <p className="py-3 text-sm text-muted-foreground">Nenhum módulo conectado.</p>}
            </div>
            <PageControls {...paging} label="Módulos" />
          </div>
          {simulated && <div className="rounded-2xl border border-info/25 bg-info/5 p-2">
            <h2 className="text-sm font-semibold">Simulação</h2>
            <div className="grid gap-2">
              {[1, 2].map(address => <label key={address} className="flex h-9 cursor-pointer items-center justify-between gap-2 rounded-xl bg-card px-2 text-xs">
                <span>Padrão <span className="font-mono text-muted-foreground">{addressLabel(address)}</span></span>
                <input type="checkbox" role="switch" className="size-5 accent-primary"
                  disabled={changing !== null} checked={modules.some(module => module.address === address)}
                  onChange={event => void toggle(address, event.target.checked)} />
              </label>)}
            </div>
            <button className="mt-2 h-9 w-full rounded-xl border border-info/25 bg-card text-xs" onClick={() => setSimulationOpen(true)}>Todos os tipos de módulo</button>
          </div>}
        </aside>
        <div className="min-w-0">
          {selected && reading ? <div className="grid gap-2">
            <div className="flex items-center justify-between gap-2 rounded-2xl border border-border bg-card p-2">
              <div><h2 className="text-sm font-semibold">{selected.name} <span className="ml-1 font-mono text-muted-foreground">{addressLabel(selected.address)}</span></h2>
              </div>
              {simulated && <button className={controlClass + " ml-auto"} onClick={() => setValuesOpen(true)}>Valores</button>}
              <button type="button" className={controlClass} disabled={busy} onClick={() => void inspect(selected)} aria-label="Atualizar leituras">
                <RefreshCw className={"size-4 " + (busy ? "animate-spin" : "")} aria-hidden />
              </button>
            </div>
            {selected.capabilities.includes("ambiental") && <div className="grid grid-cols-3 gap-2">
              <MetricTile compact icon={Thermometer} label="Temperatura" value={reading.values.temperature_c ?? "—"} unit="°C" />
              <MetricTile compact icon={Droplets} label="Umidade" value={reading.values.humidity_percent ?? "—"} unit="%" />
              <MetricTile compact icon={Lightbulb} label="Luz" value={reading.values.light_percent ?? "—"} unit="%" />
            </div>}
            {selected.capabilities.includes("infravermelho") && <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-border bg-card p-2">
              <Radio className="size-4 text-info" aria-hidden /><span className="mr-auto text-xs font-medium">Infravermelho</span>
              {reading.values.infrared.map((detected, index) => <StatusPill key={index} level={detected ? "warn" : "ok"} label={"IR " + (index + 1) + " · " + (detected ? "Detectou" : "Livre")} />)}
            </div>}
            <div className="grid grid-cols-2 gap-2">
            {selected.capabilities.includes("motor_de_passo") && <section className="rounded-2xl border border-border bg-card p-2">
              <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold"><RotateCw className="size-4 text-info" aria-hidden />Motor de passo</h3>
              <fieldset disabled={busy} className="flex items-end gap-2">
                <label className="grid min-w-0 flex-1 gap-1 text-xs text-muted-foreground">Passos
                  <input type="number" min={-100000} max={100000} value={steps} onChange={event => setSteps(Number(event.target.value))}
                    className={controlClass + " w-full min-w-0 text-foreground"} />
                </label>
                <button className={controlClass + " bg-primary/15 text-primary"} disabled={!Number.isInteger(steps) || Math.abs(steps) > 100000}
                  onClick={() => void act("stepper.move", steps)}>Mover</button>
              </fieldset>
              <button type="button" onClick={() => void stop()} className="mt-2 flex h-10 w-full items-center justify-center gap-2 rounded-xl border border-err/25 bg-err/10 px-3 text-xs font-medium text-err active:scale-95">
                <Square className="size-4" aria-hidden />Parar e desenergizar
              </button>
            </section>}
            {selected.capabilities.includes("servomotor") && <section className="rounded-2xl border border-border bg-card p-2">
              <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold"><RotateCw className="size-4 text-info" aria-hidden />Servomotor</h3>
              <fieldset disabled={busy} className="grid gap-2">
                <label className="grid min-w-0 flex-1 gap-2 text-xs text-muted-foreground">Ângulo · {degrees}°
                  <input type="range" min={0} max={180} value={degrees} onChange={event => setDegrees(Number(event.target.value))} className="w-full accent-primary" />
                </label>
                <button className={controlClass + " bg-primary/15 text-primary"} onClick={() => void act("servo.position", degrees)}>Posicionar</button>
              </fieldset>
            </section>}
            </div>
          </div> : <div className="flex min-h-48 h-full flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-border bg-card/50 p-6 text-center">
            {busy ? <LoaderCircle className="size-9 animate-spin text-info" aria-hidden /> : <Unplug className="size-9 text-muted-foreground" aria-hidden />}
            <h2 className="text-sm font-semibold">{busy ? "Consultando módulo…" : "Selecione um módulo"}</h2>
            <p className="max-w-60 text-xs text-muted-foreground">Consulte os sensores e teste cada atuador pelos controles do módulo.</p>
          </div>}
        </div>
      </div>
      <FeedbackDialog message={error} onClose={() => setError(null)} />
      {simulationOpen && <ModuleSimulationDialog modules={modules} onClose={() => setSimulationOpen(false)} />}
      {valuesOpen && selected && reading && <ModuleValuesDialog module={selected} readings={reading.values}
        onClose={() => setValuesOpen(false)} onSaved={() => void inspect(selected)} />}
    </section>
  );
}
