import { useEffect, useState } from "react";
import { Plus, Trash2, Boxes, Check } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Dialog, DialogContent, DialogBody, DialogFooter, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { PendingMessages } from "./header-notices";
import { moduleIconUrl, resourceIconUrl, type ResourceIconKind } from "./blockly/module-icons";
import { MODULE_KINDS, suggestBindings, bindingIssues, usedResources, type ModuleResource, type ModuleBindings, type ModuleKind } from "../lib/project-modules";
import type { NativeDeviceStatus, SerModule } from "../lib/ser-client";

const moduleColors: Record<ModuleKind, string> = { ambiental: "#167c68", infravermelho: "#a77514", servomotor: "#9751a4", motor_de_passo: "#426caf" };
const nativeResources: { id: string; name: string; icon: ResourceIconKind }[] = [
  { id: "imu", name: "IMU", icon: "gyroscope" }, { id: "camera", name: "Câmera", icon: "camera" },
  { id: "microphone", name: "Microfone", icon: "microphone" }, { id: "speaker", name: "Alto-falante", icon: "speaker" },
  { id: "display", name: "Tela", icon: "display" },
];
function ModuleIcon({ kind }: { kind: ModuleKind }) {
  return <span className="grid size-9 shrink-0 place-items-center rounded-lg" style={{ backgroundColor: moduleColors[kind] }}>
    <img src={moduleIconUrl([kind])} alt="" className="size-6" />
  </span>;
}

type Props = { workspace: Record<string, unknown>; resources: ModuleResource[]; bindings: ModuleBindings; modules: SerModule[];
  nativeDevices?: Record<string, NativeDeviceStatus>;
  connected: boolean; running: boolean; onClose: () => void; onApply: (items: ModuleResource[], bindings: ModuleBindings) => void };
export function ModuleMappingDialog(props: Props) {
  const [items, setItems] = useState(() => structuredClone(props.resources));
  const [bindings, setBindings] = useState(() => structuredClone(props.bindings));
  const [error, setError] = useState("");
  const used = usedResources(props.workspace);
  const issues = props.connected ? bindingIssues(items, bindings, props.modules, used) : [];
  const update = (id: string, name: string) => setItems(current => current.map(item => item.id === id ? { ...item, name } : item));
  const add = (kind: ModuleKind) => setItems(current => {
    if (current.length >= 32) return current;
    let index = 1;
    while (current.some(item => item.name.trim().toLocaleLowerCase() === `${MODULE_KINDS[kind]} ${index}`.toLocaleLowerCase())) index++;
    return [...current, { id: `module-${crypto.randomUUID()}`, kind, name: `${MODULE_KINDS[kind]} ${index}` }];
  });
  useEffect(() => {
    if (props.connected) setBindings(current => suggestBindings(items, props.modules, { ...props.bindings, ...current }));
  }, [props.modules, props.bindings, props.connected, items]);

  return <Dialog open onOpenChange={open => { if (!open) props.onClose(); }}>
    <DialogContent className="flex max-h-[90dvh] flex-col gap-0 overflow-hidden sm:max-w-4xl">
      <DialogHeader icon={Boxes}>
        <DialogTitle>Módulos do projeto</DialogTitle>
        <DialogDescription>{props.connected
          ? "Associe os módulos do projeto aos dispositivos disponíveis no SER. Os blocos usam os nomes definidos aqui."
          : "Cadastre e nomeie os módulos usados pelo programa. Ao conectar um SER, as associações aparecerão aqui."}</DialogDescription>
      </DialogHeader>
      <DialogBody className="space-y-5">
        <PendingMessages messages={issues} />
        {props.running && <p className="text-sm text-muted-foreground">As alterações valerão na próxima execução.</p>}
        <section className="space-y-2" aria-label="Adicionar módulo ao projeto">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Adicionar módulo</h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {(Object.entries(MODULE_KINDS) as [ModuleKind, string][]).map(([kind, name]) =>
              <button key={kind} type="button" aria-label={`Adicionar ${name}`} disabled={items.length >= 32} onClick={() => add(kind)}
                className="flex min-w-0 items-center gap-2 rounded-lg border border-border bg-card p-2 text-left text-xs font-medium transition-colors hover:bg-accent focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50">
                <ModuleIcon kind={kind} /><span className="min-w-0 flex-1">{name}</span><Plus aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground" />
              </button>)}
          </div>
        </section>
        <section className="space-y-2" aria-label="Módulos cadastrados">
          <h3 className="flex items-center justify-between text-sm font-semibold">Módulos do projeto<span className="text-xs font-normal text-muted-foreground">{items.length}/32</span></h3>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {items.map(item => <div key={item.id} className="min-w-0 rounded-lg border border-border bg-card/60 p-2.5">
              <div className="flex min-w-0 items-center gap-2">
                <ModuleIcon kind={item.kind} />
                <label className="grid min-w-0 flex-1 gap-1 text-[11px] text-muted-foreground">{MODULE_KINDS[item.kind]}
                  <Input className="h-8 text-sm text-foreground" aria-label={`Nome de ${item.name}`} maxLength={64} value={item.name} onChange={event => update(item.id, event.target.value)} />
                </label>
                <Button className="size-7 shrink-0 text-muted-foreground hover:text-destructive" variant="ghost" size="icon" disabled={used.has(item.id)} aria-label={`Remover ${item.name}`}
                  title={used.has(item.id) ? "Substitua as referências nos blocos antes de remover." : "Remover módulo"}
                  onClick={() => {
                    setItems(current => current.filter(other => other.id !== item.id));
                    setBindings(current => { const next = { ...current }; delete next[item.id]; return next; });
                  }}><Trash2 className="size-3.5" /></Button>
              </div>
              {props.connected && <label className="mt-2 flex min-w-0 items-center gap-2 border-t border-border/60 pt-2 text-[11px] text-muted-foreground"><span className="shrink-0">SER</span>
                <select className="h-8 min-w-0 flex-1 rounded border border-border bg-background px-2 text-xs text-foreground" aria-label={`Associação de ${item.name}`}
                  value={bindings[item.id] ? `${bindings[item.id].address}:${bindings[item.id].channel}` : ""}
                  onChange={event => { const next = { ...bindings }; if (!event.target.value) delete next[item.id]; else { const [address, channel] = event.target.value.split(":").map(Number); next[item.id] = { address, channel }; } setBindings(suggestBindings(items, props.modules, next)); }}>
                  <option value="">Selecione o módulo / canal</option>
                  {props.modules.filter(module => module.capabilities.includes(item.kind)).flatMap(module => Array.from({ length: item.kind === "infravermelho" ? module.infrared_channels ?? 1 : 1 }, (_, channel) =>
                    <option key={`${module.address}:${channel}`} value={`${module.address}:${channel}`}>{module.name} · endereço {module.address}{item.kind === "infravermelho" ? ` · canal ${channel + 1}` : ""}</option>))}
                </select>
              </label>}
              {props.connected && issues.filter(issue => issue.includes(`“${item.name}”`)).map(issue =>
                <p key={issue} className="mt-2 text-xs text-amber-700 dark:text-amber-400">{issue}</p>)}
            </div>)}
          </div>
          {!items.length && <p className="rounded-lg border border-dashed border-border p-4 text-center text-sm text-muted-foreground">Escolha um tipo acima para adicionar o primeiro módulo.</p>}
          {props.connected && !props.modules.length && <p role="status" className="text-sm text-muted-foreground">Nenhum módulo foi detectado no SER. A lista será atualizada quando o inventário mudar.</p>}
        </section>
        <section className="space-y-2 border-t border-border pt-3" aria-label="Recursos nativos fixos">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Integrados ao SER · fixos</h3>
          <ul className="flex flex-wrap gap-2">
            {nativeResources.map(({ id, name, icon }) => <li key={id} className={`flex items-center gap-2 rounded-md border px-2 py-1.5 text-xs ${props.connected && props.nativeDevices?.[id]?.available === false ? "border-destructive/50 bg-destructive/10 text-destructive" : "border-border"}`} title={props.connected ? props.nativeDevices?.[id]?.detail ?? undefined : undefined}>
              <span className="grid size-6 place-items-center rounded bg-slate-600"><img src={resourceIconUrl(icon)} alt="" className="size-4" /></span>
              {name}{props.connected && <span className={props.nativeDevices?.[id]?.available === false ? "text-destructive" : "text-muted-foreground"}>
                · {props.nativeDevices?.[id] ? props.nativeDevices[id].available === true ? "Disponível" : props.nativeDevices[id].available === false ? "Indisponível" : "Não verificável" : "Aguardando estado"}</span>}
            </li>)}
          </ul>
        </section>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      </DialogBody>
      <DialogFooter><Button variant="outline" onClick={props.onClose}>Cancelar</Button><Button onClick={() => {
        if (items.some(item => !item.name.trim())) { setError("Informe um nome para cada módulo."); return; }
        if (new Set(items.map(item => item.name.trim().toLocaleLowerCase())).size !== items.length) { setError("Use nomes diferentes para os módulos."); return; }
        props.onApply(items.map(item => ({ ...item, name: item.name.trim() })), bindings);
      }}><Check />Aplicar módulos</Button></DialogFooter>
    </DialogContent>
  </Dialog>;
}
