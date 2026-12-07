import { CircleAlert, TriangleAlert } from "lucide-react";

const routine = new Set([
  "Dispositivo conectado", "Dispositivo desconectado", "Conectando ao dispositivo", "Reconectando ao dispositivo", "Executando no SER",
  "Parando execução", "Execução concluída", "Execução interrompida", "Programa recebido; iniciando execução",
  "Programa salvo no dispositivo", "Projeto salvo neste navegador", "Cópia salva neste navegador", "Projeto excluído do navegador",
]);
export function pendingNotice(message: string): string | undefined {
  const text = message.trim();
  return text && !routine.has(text.replace(/[.…]+$/, "")) ? text : undefined;
}

export function PendingBadge({ messages }: { messages: (string | undefined)[] }) {
  const pending = [...new Set(messages.filter(Boolean))] as string[];
  if (!pending.length) return null;
  return <span className="ml-auto inline-flex shrink-0 items-center text-amber-600 dark:text-amber-400" title={pending.join("\n")}>
    <CircleAlert className="size-4" aria-hidden="true" />
    <span className="sr-only">Com pendências</span>
  </span>;
}

export function PendingMessages({ messages, title = "Pendências para resolver" }: { messages: (string | undefined)[]; title?: string }) {
  const pending = [...new Set(messages.filter(Boolean))] as string[];
  if (!pending.length) return null;
  return <section aria-label={title} className="rounded-lg border border-amber-500/30 bg-amber-500/8 p-3 text-sm">
    <div className="flex items-center gap-2 font-semibold text-amber-800 dark:text-amber-300"><TriangleAlert className="size-4 shrink-0" aria-hidden="true" />{title}</div>
    <ul className="mt-2 space-y-1.5 pl-6 text-foreground">{pending.map(message => <li className="list-disc break-words" key={message}>{message}</li>)}</ul>
  </section>;
}
