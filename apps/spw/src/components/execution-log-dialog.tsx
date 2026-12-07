import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";

export type ExecutionLogLevel = "info" | "success" | "error";

export type ExecutionLogEntry = {
  id: number;
  time: string;
  level: ExecutionLogLevel;
  message: string;
};

const COLOURS: Record<ExecutionLogLevel, string> = {
  info: "text-muted-foreground",
  success: "text-emerald-500",
  error: "text-destructive",
};

function time(value: string) {
  try {
    return new Date(value).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return value;
  }
}

export function ExecutionLogDialog({ open, entries, onOpenChange }: {
  open: boolean;
  entries: ExecutionLogEntry[];
  onOpenChange: (open: boolean) => void;
}) {
  const [level, setLevel] = useState("all");
  const [follow, setFollow] = useState(true);
  const [copyStatus, setCopyStatus] = useState("");
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (open && follow && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [open, follow, entries, level]);
  if (!open) return null;
  const shown = entries.filter(entry => level === "all" || entry.level === level);
  return <section aria-label="Log de execução" className="flex h-[min(16rem,40dvh)] shrink-0 flex-col border-t border-border bg-card">
    <header className="flex flex-wrap items-center gap-3 border-b border-border px-3 py-2 text-xs">
      <h2 className="mr-auto text-sm font-semibold">Log de execução</h2>
      <label className="flex items-center gap-2">Mostrar
        <select aria-label="Filtrar log" value={level} onChange={event => setLevel(event.target.value)} className="rounded border border-border bg-background p-1">
          <option value="all">Todos</option><option value="error">Erros</option><option value="success">Sucessos</option><option value="info">Informações</option>
        </select>
      </label>
      <label className="flex items-center gap-1.5"><input type="checkbox" checked={follow} onChange={event => setFollow(event.target.checked)} /> Acompanhar</label>
      <button type="button" className="spw-menu-trigger" onClick={async () => {
        try { await navigator.clipboard.writeText(shown.map(entry => `${time(entry.time)} [${entry.level}] ${entry.message}`).join("\n")); setCopyStatus("Log copiado"); }
        catch { setCopyStatus("Não foi possível copiar o log"); }
      }}>Copiar</button>
      <span role="status">{copyStatus}</span>
      <button type="button" className="grid size-7 place-items-center rounded hover:bg-secondary" aria-label="Fechar log de execução" onClick={() => onOpenChange(false)}><X size={16} /></button>
    </header>
    <ol ref={list} className="min-h-0 flex-1 overflow-auto p-2 font-mono text-xs">
      {shown.length === 0 ? <li className="p-3 text-muted-foreground">{entries.length ? "Nenhum evento neste filtro." : "Nenhum evento ainda. Conecte o SER e execute um programa."}</li> : shown.map(entry =>
        <li key={entry.id} className="grid grid-cols-[auto_auto_minmax(0,1fr)] gap-2 border-b border-border/50 px-2 py-1.5 last:border-0">
          <time className="text-muted-foreground">{time(entry.time)}</time>
          <span className={COLOURS[entry.level]}>{entry.level === "error" ? "Erro" : entry.level === "success" ? "Sucesso" : "Info"}</span>
          <span className="break-words">{entry.message}</span>
        </li>)}
    </ol>
  </section>;
}
