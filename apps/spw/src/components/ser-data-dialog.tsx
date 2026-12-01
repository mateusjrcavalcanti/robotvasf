import { useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import type { SerData } from "../lib/ser-client";

export function SerDataDialog({ active, values, onSend, onClose }: {
  active: boolean; values: SerData[];
  onSend: (channel: string, value: SerData["value"]) => Promise<void>;
  onClose: () => void;
}) {
  const [channel, setChannel] = useState("entrada");
  const [kind, setKind] = useState("number");
  const [text, setText] = useState("0");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  return <Dialog open onOpenChange={open => { if (!open) onClose(); }}>
    <DialogContent>
      <DialogHeader><DialogTitle>Dados do SER</DialogTitle>
        <DialogDescription>Envie valores ao programa ativo e acompanhe os valores publicados pelos blocos Dados SER.</DialogDescription>
      </DialogHeader>
      <form className="grid gap-3" onSubmit={async event => {
        event.preventDefault(); setError(""); setSending(true);
        try {
          if (kind === "number" && (!text.trim() || !Number.isFinite(Number(text)))) throw Error("Informe um número válido");
          if (kind === "boolean" && !["true", "false"].includes(text)) throw Error("Use true ou false");
          const value = kind === "number" ? Number(text) : kind === "boolean" ? text === "true" : kind === "null" ? null : text;
          await onSend(channel, value);
        } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); }
        finally { setSending(false); }
      }}>
        <label className="grid gap-1 text-sm">Canal<Input value={channel} maxLength={32} pattern="[A-Za-z0-9_.-]{1,32}" required onChange={e => setChannel(e.target.value)} /></label>
        <label className="grid gap-1 text-sm">Tipo<select className="rounded-md border border-input bg-background p-2" value={kind} onChange={e => setKind(e.target.value)}>
          <option value="number">Número</option><option value="string">Texto</option><option value="boolean">Booleano (true/false)</option><option value="null">Nulo</option>
        </select></label>
        {kind !== "null" && <label className="grid gap-1 text-sm">Valor<Input value={text} onChange={e => setText(e.target.value)} /></label>}
        <Button type="submit" disabled={!active || sending}>{sending ? "Enviando…" : "Enviar ao programa"}</Button>
        {!active && <p className="text-sm text-muted-foreground">Inicie um programa para enviar dados.</p>}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      </form>
      <div className="max-h-48 overflow-auto text-sm" aria-live="polite">
        {values.length ? values.map(item => <p key={`${item.execution_id}:${item.sequence}`} className="break-all font-mono">{item.channel}: {JSON.stringify(item.value)}</p>) : <p className="text-muted-foreground">Nenhum valor recebido nesta execução.</p>}
      </div>
    </DialogContent>
  </Dialog>;
}
