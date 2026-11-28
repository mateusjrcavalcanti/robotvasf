import { FileCode } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../ui/dialog";
import { PythonPreview } from "./python-preview";

export function CodeDialog({
  code,
  name,
  open: showCode,
  onOpenChange: setShowCode,
}: {
  code: string;
  name: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={showCode} onOpenChange={setShowCode}>
      <DialogContent className="spw-python-dialog h-[min(36rem,calc(100dvh-2rem))] max-w-[min(56rem,calc(100dvw-2rem))] grid-rows-[auto_auto_minmax(0,1fr)_auto] gap-0 overflow-hidden border-[var(--python-border)] bg-[var(--python-chrome)] p-0 text-[var(--python-foreground)] sm:max-w-[min(56rem,calc(100dvw-2rem))]">
        <DialogHeader className="border-b border-[var(--python-border)] px-4 py-3 pr-12 text-left">
          <DialogTitle className="text-sm">Código Python</DialogTitle>
          <DialogDescription className="sr-only">
            Prévia do código gerado para a aba ativa.
          </DialogDescription>
        </DialogHeader>
        <div className="min-w-0 border-b border-[var(--python-border)] px-4 py-2 font-mono text-xs">
          <span className="flex min-w-0 items-center gap-2">
            <FileCode aria-hidden="true" className="size-4 shrink-0 text-[var(--python-icon)]" />
            <span className="truncate">{name.trim() || "programa"}.py</span>
          </span>
        </div>
        {showCode && <PythonPreview code={code} />}
        <footer className="flex justify-between border-t border-[var(--python-border)] px-4 py-2 font-mono text-xs text-[var(--python-muted)]">
          <span>Somente leitura</span>
          <span>Python</span>
        </footer>
      </DialogContent>
    </Dialog>
  );
}
