import { Copy, FileCode, Pencil, Trash2 } from "lucide-react";

import type { RobotProject } from "../../lib/project";

const dateFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
export function ProjectTile({
  project,
  savingAs,
  disabled,
  onOpen,
  onRename,
  onDelete,
  onDuplicate,
}: {
  project: Pick<RobotProject, "id" | "name" | "updatedAt">;
  savingAs: boolean;
  disabled: boolean;
  onOpen: () => void;
  onRename: () => void;
  onDelete: () => void;
  onDuplicate: () => void;
}) {
  const details = (
    <>
      <FileCode aria-hidden="true" className="size-6 shrink-0 text-primary" />
      <span className="min-w-0 flex-1 text-left">
        <span className="block break-all text-sm font-medium leading-snug">{project.name}</span>
        <span className="mt-0.5 block text-xs text-muted-foreground">Alterado em {dateFormat.format(new Date(project.updatedAt))}</span>
      </span>
    </>
  );

  return (
    <li className="flex min-w-0 flex-wrap items-center gap-1 rounded-lg border border-border bg-card p-1.5">
      {savingAs ? (
        <div className="flex min-w-0 flex-1 items-center gap-3 px-2 py-1.5">{details}</div>
      ) : (
        <>
          <button type="button" disabled={disabled} onClick={onOpen}
            className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-1.5 hover:bg-interaction-hover focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"
            aria-label={`Abrir ${project.name}`}>{details}</button>
          <div className="ml-auto flex shrink-0 items-center gap-0.5" aria-label={`Ações de ${project.name}`}>
            <button type="button" disabled={disabled} onClick={onRename} aria-label={`Renomear ${project.name}`} title="Renomear"
              className="grid size-9 place-items-center rounded-md hover:bg-interaction-hover focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"><Pencil className="size-4" /></button>
            <button type="button" disabled={disabled} onClick={onDuplicate} aria-label={`Duplicar ${project.name}`} title="Duplicar"
              className="grid size-9 place-items-center rounded-md hover:bg-interaction-hover focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"><Copy className="size-4" /></button>
            <button type="button" disabled={disabled} onClick={onDelete} aria-label={`Excluir ${project.name}`} title="Excluir"
              className="grid size-9 place-items-center rounded-md text-destructive hover:bg-interaction-hover focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"><Trash2 className="size-4" /></button>
          </div>
        </>
      )}
    </li>
  );
}
