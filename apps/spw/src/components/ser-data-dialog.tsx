import { useState } from "react";
import { CheckCircle2, Send } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import type { SerData } from "../lib/ser-client";

export function SerDataDialog({ channels, onSend, onClose }: {
  channels: string[]; onSend: (channel: string, value: SerData["value"]) => Promise<void>; onClose: () => void;
}) {
  const [channel, setChannel] = useState(channels[0] ?? "");
  const [kind, setKind] = useState("number");
  const [input, setInput] = useState("0");
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const [sending, setSending] = useState(false);
  return <Dialog open onOpenChange={open => { if (!open && !sending) onClose(); }}><DialogContent>
    <DialogHeader icon={Send}><DialogTitle>Entradas do programa</DialogTitle><DialogDescription>Envie um valor para um canal do programa em execução no SER.</DialogDescription></DialogHeader>
    <form className="flex min-h-0 flex-1 flex-col" onSubmit={async event => {
      event.preventDefault(); setError(""); setSent(false); setSending(true);
      try {
        if (kind === "number" && (!input.trim() || !Number.isFinite(Number(input)))) throw Error("Informe um número válido");
        const value = kind === "number" ? Number(input) : kind === "boolean" ? input === "true" : kind === "null" ? null : input;
        await onSend(channel, value); setSent(true);
      } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
      finally { setSending(false); }
    }}>
      <DialogBody className="space-y-4">
        <fieldset disabled={sending} className="spw-dialog-card grid gap-4">
          <label className="grid gap-1.5 text-sm font-medium">Canal de destino<select className="rounded-md border border-input bg-background p-2" value={channel} onChange={event => { setChannel(event.target.value); setSent(false); }}>{channels.map(item => <option key={item} value={item}>{item}</option>)}</select></label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-1.5 text-sm font-medium">Tipo de dado<select className="rounded-md border border-input bg-background p-2" value={kind} onChange={event => { const next = event.target.value; setKind(next); setInput(next === "boolean" ? "true" : next === "number" ? "0" : ""); setSent(false); }}>
              <option value="number">Número</option><option value="string">Texto</option><option value="boolean">Booleano</option><option value="null">Nulo</option>
            </select></label>
            {kind !== "null" && <label className="grid gap-1.5 text-sm font-medium">Valor{kind === "boolean" ? <select className="rounded-md border border-input bg-background p-2" value={input} onChange={event => { setInput(event.target.value); setSent(false); }}><option value="true">Verdadeiro</option><option value="false">Falso</option></select> : <Input value={input} onChange={event => { setInput(event.target.value); setSent(false); }} />}</label>}
          </div>
        </fieldset>
        {sent && <p role="status" className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-400"><CheckCircle2 className="size-4" />Valor enviado ao canal {channel}.</p>}
        {error && <p role="alert" className="rounded-lg border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive">{error}</p>}
      </DialogBody>
      <DialogFooter><Button type="button" variant="outline" disabled={sending} onClick={onClose}>Fechar</Button><Button type="submit" disabled={sending || !channel}><Send />{sending ? "Enviando" : "Enviar valor"}</Button></DialogFooter>
    </form>
  </DialogContent></Dialog>;
}
