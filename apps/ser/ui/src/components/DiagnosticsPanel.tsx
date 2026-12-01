import { useState } from "react";
import { Activity, Bluetooth, Boxes, Cpu, Wifi } from "lucide-react";
import type { SerStatus } from "../lib/ser-api";
import { ScreenHeader, StatusPill } from "./kiosk/ui";
import { FeedbackDialog } from "./kiosk/feedback-dialog";
import { PiPanel } from "./PiPanel";

export function DiagnosticsPanel({ state, onBack }: { state: SerStatus; onBack: () => void }) {
  const [showError, setShowError] = useState(false);
  const cards = [
    { label: "Ambiente", value: state.mode === "simulation" ? "Simulação" : "Raspberry Pi", icon: Cpu },
    { label: "Wi-Fi", value: state.wifi, icon: Wifi },
    { label: "Bluetooth", value: state.bluetooth, icon: Bluetooth },
    { label: "Módulos", value: String(state.modules.length), icon: Boxes },
  ];
  return <section className="ser-original-screen flex flex-col">
    <ScreenHeader title="Diagnóstico" subtitle="Estado do SER e testes do módulo principal" icon={Activity} onBack={onBack}
      action={state.hardware_error ? <button type="button" onClick={() => setShowError(true)}><StatusPill level="warn" label="Ver falha" /></button> : <StatusPill level="ok" label="SER online" />} />
    <div className="flex min-h-0 flex-1 flex-col gap-2 p-2">
      <div className="grid h-14 shrink-0 grid-cols-4 gap-2">
        {cards.map(({ label, value, icon: Icon }) => <div key={label} className="flex items-center gap-2 rounded-xl border border-border bg-card p-2">
          <Icon className={"size-5 shrink-0 " + (value === "conectado" ? "text-ok" : "text-info")} aria-hidden />
          <div className="min-w-0"><p className="text-[11px] text-muted-foreground">{label}</p><p className="text-xs font-semibold">{value}</p></div>
        </div>)}
      </div>
      <PiPanel simulated={state.mode === "simulation"} />
    </div>
    <FeedbackDialog message={showError ? state.hardware_error ?? null : null} onClose={() => setShowError(false)} title="Falha no hardware" />
  </section>;
}
