import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

export function usePagedItems<T>(items: T[], size: number) {
  const [requested, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(items.length / size));
  const page = Math.min(requested, pages - 1);
  return { items: items.slice(page * size, (page + 1) * size), page, pages, setPage };
}

export function PageControls({ page, pages, setPage, label }: {
  page: number; pages: number; setPage: (page: number) => void; label: string;
}) {
  if (pages <= 1) return null;
  return <nav aria-label={label} className="flex h-9 shrink-0 items-center justify-between gap-2 text-xs">
    <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={`Página anterior: ${label}`}
      className="flex h-9 w-11 items-center justify-center rounded-lg bg-secondary/60 disabled:opacity-30"><ChevronLeft className="size-4" /></button>
    <span aria-live="polite">{page + 1} / {pages}</span>
    <button type="button" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} aria-label={`Próxima página: ${label}`}
      className="flex h-9 w-11 items-center justify-center rounded-lg bg-secondary/60 disabled:opacity-30"><ChevronRight className="size-4" /></button>
  </nav>;
}

export function PagedText({ text }: { text: string }) {
  const lines = text.split(/\r?\n/).flatMap(line => line.match(/.{1,48}/gu) ?? [""]);
  const paging = usePagedItems(lines, 6);
  return <div className="grid gap-2">
    <p className="whitespace-pre-wrap break-all font-mono text-xs leading-4">{paging.items.join("\n")}</p>
    <PageControls {...paging} label="Texto" />
  </div>;
}
