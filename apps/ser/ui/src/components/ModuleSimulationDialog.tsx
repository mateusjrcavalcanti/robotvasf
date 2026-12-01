import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { readSer, type SerModule } from "../lib/ser-api";

const groups = ["Padrão", "Ambiental", "Infravermelho", "Motor de passo", "Servomotor"];
export function ModuleSimulationDialog({ modules, onClose }: { modules: SerModule[]; onClose: () => void }) {
  const [catalog, setCatalog] = useState<SerModule[]>([]);
  const [group, setGroup] = useState(groups[0]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { const controller = new AbortController();
    void readSer<{ modules: SerModule[] }>("/api/simulation/modules/catalog", controller.signal)
      .then(result => setCatalog(result.modules)).catch(cause => { if (!controller.signal.aborted) setError(String(cause)); });
    return () => controller.abort();
  }, []);
  return <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/60 p-3">
    <section role="dialog" aria-modal="true" aria-label="Módulos simulados" className="grid w-[740px] gap-3 rounded-2xl border border-border bg-popover p-4 shadow-xl">
      <header className="flex items-center justify-between"><h2 className="font-semibold">Módulos simulados</h2>
        <button aria-label="Fechar simulação" onClick={onClose} className="grid size-10 place-items-center rounded-xl bg-secondary"><X className="size-5" /></button></header>
      <div className="flex gap-1">{groups.map(name => <button key={name} onClick={() => setGroup(name)} aria-pressed={group === name}
        className={"h-10 flex-1 rounded-lg px-1 text-xs " + (group === name ? "bg-primary text-primary-foreground" : "bg-secondary")}>{name}</button>)}</div>
      <div className="grid h-[208px] content-start grid-cols-4 gap-2">{catalog.filter(module => module.name === group).map(module => {
        const present = modules.some(item => item.address === module.address);
        return <label key={module.address} className="flex h-11 items-center justify-between gap-2 rounded-xl border border-border bg-card px-3 text-sm">
          <span className="font-mono">0x{module.address.toString(16).padStart(2, "0").toUpperCase()}</span>
          <input type="checkbox" role="switch" className="size-5 accent-primary" checked={present} disabled={busy}
            onChange={async event => {
              const checked = event.target.checked;
              setBusy(true); setError("");
              try {
                const response = await fetch(`/api/simulation/modules/${module.address}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ present: checked }) });
                if (!response.ok) throw Error("Não foi possível alterar a presença do módulo.");
              } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
            }} />
        </label>;
      })}</div>
      <p className="h-8 text-xs text-muted-foreground" role="status">{error || "Cada endereço representa um módulo removível. A remoção também é informada ao SPW."}</p>
    </section>
  </div>;
}
