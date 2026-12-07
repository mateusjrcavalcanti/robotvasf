import { useState } from "react";
import { FileCode, Copy } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../ui/dialog";
import { Button } from "../ui/button";
import { PendingMessages } from "../header-notices";
import { PythonPreview } from "./python-preview";

export function CodeDialog({
  code,
  issue,
  name,
  open: showCode,
  onOpenChange: setShowCode,
}: {
  code: string;
  issue?: string;
  name: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [copyStatus, setCopyStatus] = useState("");
  return (
    <Dialog open={showCode} onOpenChange={setShowCode}>
      <DialogContent className="spw-python-dialog grid h-[min(36rem,calc(100dvh-2rem))] max-w-[min(56rem,calc(100dvw-2rem))] grid-rows-[auto_auto_minmax(0,1fr)_auto] gap-0 overflow-hidden border-[var(--python-border)] bg-[var(--python-chrome)] p-0 text-[var(--python-foreground)] sm:max-w-[min(56rem,calc(100dvw-2rem))]">
        <DialogHeader icon={FileCode} className="border-[var(--python-border)] bg-[var(--python-chrome)]">
          <DialogTitle>Código Python</DialogTitle>
          <DialogDescription>
            Prévia do código gerado para a aba ativa.
          </DialogDescription>
        </DialogHeader>
        <div className="min-w-0 border-b border-[var(--python-border)] px-4 py-2 font-mono text-xs">
          <span className="flex min-w-0 items-center gap-2">
            <FileCode aria-hidden="true" className="size-4 shrink-0 text-[var(--python-icon)]" />
            <span className="truncate">{name.trim() || "programa"}.py</span>
          </span>
          {issue && <div className="mt-3 font-sans"><PendingMessages messages={[issue]} title="Revise os blocos do projeto" /></div>}
        </div>
        {showCode && <PythonPreview code={code} />}
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--python-border)] px-4 py-2 font-mono text-xs text-[var(--python-muted)]">
          <span>Somente leitura</span>
          <Button type="button" size="sm" variant="outline" onClick={async () => {
            try { await navigator.clipboard.writeText(code); setCopyStatus("Código copiado"); }
            catch { setCopyStatus("Não foi possível copiar"); }
          }}><Copy />Copiar código</Button>
          <span role="status">{copyStatus}</span>
          <span>Python</span>
        </footer>
      </DialogContent>
    </Dialog>
  );
}
