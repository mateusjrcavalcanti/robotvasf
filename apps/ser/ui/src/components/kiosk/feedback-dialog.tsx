import { useEffect } from "react";
import { TriangleAlert, X } from "lucide-react";
import { PagedText } from "./pagination";

export function FeedbackDialog({ message, onClose, title = "Não foi possível concluir" }: {
  message: string | null; onClose: () => void; title?: string;
}) {
  useEffect(() => {
    if (!message) return;
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [message, onClose]);
  if (!message) return null;
  return <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <section role="dialog" aria-modal="true" aria-label={title} className="grid w-[540px] max-w-full gap-4 rounded-2xl border border-border bg-popover p-4 shadow-xl">
      <header className="flex items-center gap-2"><TriangleAlert className="size-5 shrink-0 text-warn" />
        <h2 className="flex-1 text-sm font-semibold">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Fechar mensagem" className="flex size-10 items-center justify-center rounded-xl bg-secondary/60"><X className="size-4" /></button>
      </header>
      <PagedText key={message} text={message} />
    </section>
  </div>;
}
