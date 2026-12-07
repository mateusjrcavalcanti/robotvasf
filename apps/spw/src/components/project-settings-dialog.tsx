import { useState } from "react";
import { Camera, Check, CircleHelp, HardDrive, RefreshCw, Save } from "lucide-react";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import { PendingMessages } from "./header-notices";
import { VISION_MODES, analyzeWorkspaceVision, visionModeChangeReason, visionModeLabel, type VisionMode } from "../lib/vision";

export function VisionSettingsDialog({ mode, workspace, reason, suggested, onApply, onClose }: {
  mode: VisionMode; workspace: Record<string, unknown>; reason?: string; suggested: VisionMode | null;
  onApply: (mode: VisionMode) => void; onClose: () => void;
}) {
  const [selected, setSelected] = useState(mode);
  const analysis = analyzeWorkspaceVision(workspace, selected);
  const issue = selected === mode ? reason : analysis.requiredModes.length > 1
    ? "O projeto combina blocos de modos de visão incompatíveis. Revise os blocos."
    : analysis.incompatibleTypes.length ? "O modo selecionado não é compatível com todos os blocos do projeto." : undefined;
  return <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
    <DialogContent className="sm:max-w-2xl">
      <DialogHeader icon={Camera}><DialogTitle>Visão do projeto</DialogTitle><DialogDescription>Escolha o modo de processamento da câmera usado pelos blocos deste projeto.</DialogDescription></DialogHeader>
      <DialogBody className="space-y-4">
        <PendingMessages messages={[issue]} />
        {suggested && selected !== suggested && <Button variant="outline" onClick={() => setSelected(suggested)}><RefreshCw />Usar {visionModeLabel(suggested)}</Button>}
        <fieldset className="grid gap-2 sm:grid-cols-2"><legend className="mb-3 text-sm font-semibold">Modo de visão</legend>
          {VISION_MODES.map(item => { const blocked = visionModeChangeReason(workspace, item.id); return <label key={item.id} title={blocked} aria-disabled={Boolean(blocked)} className={`flex ${blocked ? "cursor-not-allowed opacity-50" : "cursor-pointer"} items-start gap-3 rounded-lg border p-3 transition-colors ${selected === item.id ? "border-primary bg-primary/8" : "border-border hover:bg-muted/50"}`}>
            <input type="radio" name="vision-mode" className="mt-1 accent-primary" disabled={Boolean(blocked)} checked={selected === item.id} onChange={() => setSelected(item.id)} />
            <span className="grid gap-1"><span className="text-sm font-semibold">{item.name}</span><span className="text-xs text-muted-foreground">{item.model ? "Requer modelo de IA instalado no SER" : "Processamento sem modelo neural"}</span></span>
            {selected === item.id && <Check className="ml-auto size-4 shrink-0 text-primary" aria-hidden="true" />}
          </label>; })}
        </fieldset>
        <p className="flex gap-2 text-xs text-muted-foreground"><CircleHelp className="size-4 shrink-0" />A seleção vale para este projeto. Os blocos e os modelos disponíveis no SER precisam ser compatíveis.</p>
      </DialogBody>
      <DialogFooter><Button variant="outline" onClick={onClose}>Cancelar</Button><Button disabled={Boolean(visionModeChangeReason(workspace, selected))} title={visionModeChangeReason(workspace, selected)} onClick={() => onApply(selected)}><Check />Aplicar modo</Button></DialogFooter>
    </DialogContent>
  </Dialog>;
}

export function StorageStatusDialog({ reason, onSave, onClose }: { reason?: string; onSave: () => void; onClose: () => void }) {
  return <Dialog open onOpenChange={open => { if (!open) onClose(); }}><DialogContent>
    <DialogHeader icon={HardDrive}><DialogTitle>Estado do salvamento</DialogTitle><DialogDescription>Os projetos e as abas abertas ficam armazenados neste navegador.</DialogDescription></DialogHeader>
    <DialogBody className="space-y-4"><PendingMessages messages={[reason]} /><p className="text-sm text-muted-foreground">Se o navegador estiver sem espaço ou bloquear o armazenamento, libere espaço e permita o armazenamento deste site antes de tentar novamente.</p></DialogBody>
    <DialogFooter><Button variant="outline" onClick={onClose}>Fechar</Button><Button onClick={onSave}><Save />Tentar salvar</Button></DialogFooter>
  </DialogContent></Dialog>;
}
