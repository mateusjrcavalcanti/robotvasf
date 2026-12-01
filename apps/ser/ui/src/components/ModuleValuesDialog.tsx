import { useState } from "react";
import type { ModuleReadings, SerModule } from "../lib/ser-api";

export function ModuleValuesDialog({ module, readings, onClose, onSaved }: {
  module: SerModule; readings: ModuleReadings; onClose: () => void; onSaved: () => void;
}) {
  const [values, setValues] = useState({ temperature_c: readings.temperature_c ?? 23.5,
    humidity_percent: readings.humidity_percent ?? 58, light_percent: readings.light_percent ?? 65 });
  const [infrared, setInfrared] = useState(readings.infrared);
  const [fault, setFault] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const environmental = module.capabilities.includes("ambiental");
  return <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/60 p-3">
    <form role="dialog" aria-modal="true" aria-label="Valores simulados" className="grid w-[600px] gap-4 rounded-2xl border border-border bg-popover p-4"
      onSubmit={async event => {
        event.preventDefault(); setBusy(true); setError("");
        try {
          const response = await fetch(`/api/simulation/modules/${module.address}/values`, { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ values: { ...(environmental ? values : {}), infrared, fault: fault ? "Falha de comunicação simulada" : null } }) });
          if (!response.ok) throw Error("Valores inválidos ou módulo indisponível.");
          onSaved(); onClose();
        } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
      }}>
      <h2 className="font-semibold">Valores simulados · {module.name} 0x{module.address.toString(16).padStart(2, "0")}</h2>
      {environmental && <div className="grid grid-cols-3 gap-3">
        {([['temperature_c', 'Temperatura °C', -40, 80], ['humidity_percent', 'Umidade %', 0, 100], ['light_percent', 'Luz %', 0, 100]] as const).map(([key, label, min, max]) =>
          <label key={key} className="grid gap-2 text-xs">{label}<input className="h-11 w-full rounded-lg border border-border bg-secondary px-3 text-base"
            type="number" required step="0.1" min={min} max={max} value={values[key]} onChange={event => setValues({ ...values, [key]: Number(event.target.value) })} /></label>)}
      </div>}
      <div className="flex gap-4">{infrared.map((checked, channel) => <label key={channel} className="flex h-11 items-center gap-3 text-sm">
        IR {channel + 1} detectou<input className="size-5 accent-primary" type="checkbox" checked={checked} onChange={event => setInfrared(infrared.map((value, index) => index === channel ? event.target.checked : value))} /></label>)}</div>
      <label className="flex h-11 items-center gap-3 text-sm"><input className="size-5 accent-primary" type="checkbox" checked={fault} onChange={event => setFault(event.target.checked)} />Injetar falha de comunicação</label>
      {error && <p role="alert" className="text-xs text-err">{error}</p>}
      <footer className="flex justify-end gap-3"><button type="button" disabled={busy} onClick={onClose} className="h-11 rounded-xl bg-secondary px-5">Cancelar</button>
        <button type="submit" disabled={busy} className="h-11 rounded-xl bg-primary px-5 text-primary-foreground">Aplicar</button></footer>
    </form>
  </div>;
}
