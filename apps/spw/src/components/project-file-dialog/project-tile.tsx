import * as ContextMenu from "@radix-ui/react-context-menu";
import { Copy, FileCode, FolderOpen, Pencil, Trash2 } from "lucide-react";

import type { RobotProject } from "../../lib/project";

const dateFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const tileClass =
  "flex min-w-0 w-full flex-col items-center gap-2 rounded-lg px-2 py-3 text-center text-xs font-medium";

export function ProjectTile({
  project,
  savingAs,
  disabled,
  portal,
  onOpen: openFile,
  onRename,
  onDelete,
  onDuplicate,
}: {
  project: RobotProject;
  savingAs: boolean;
  disabled: boolean;
  portal: HTMLDivElement | null;
  onOpen: () => void;
  onRename: () => void;
  onDelete: () => void;
  onDuplicate: () => void;
}) {
  const tile = (
    <>
      <FileCode aria-hidden="true" strokeWidth={1.25} className="size-12 shrink-0 text-primary" />
      <span className="line-clamp-2 w-full break-words">{project.name}</span>
    </>
  );

  return (
    <li title={`${project.name} · ${dateFormat.format(new Date(project.updatedAt))}`}>
      {savingAs ? (
        <div className={tileClass}>{tile}</div>
      ) : (
        <ContextMenu.Root modal={false}>
          <ContextMenu.Trigger asChild disabled={disabled}>
            <button
              type="button"
              disabled={disabled}
              aria-label={`Abrir ${project.name}`}
              className={`${tileClass} hover:bg-interaction-hover focus-visible:bg-interaction-hover focus-visible:outline-2 focus-visible:outline-ring data-[state=open]:bg-interaction-hover`}
              onClick={openFile}
            >
              {tile}
            </button>
          </ContextMenu.Trigger>
          <ContextMenu.Portal container={portal}>
            <ContextMenu.Content
              className="spw-menu-panel pointer-events-auto"
              collisionPadding={8}
            >
              <ContextMenu.Item className="spw-menu-item" onSelect={openFile}>
                <FolderOpen />
                Abrir
              </ContextMenu.Item>
              <ContextMenu.Item className="spw-menu-item" onSelect={onRename}>
                <Pencil />
                Renomear
              </ContextMenu.Item>
              <ContextMenu.Item className="spw-menu-item" onSelect={onDuplicate}>
                <Copy />
                Duplicar
              </ContextMenu.Item>
              <ContextMenu.Separator className="my-1 border-t border-border" />
              <ContextMenu.Item className="spw-menu-item text-destructive" onSelect={onDelete}>
                <Trash2 />
                Excluir
              </ContextMenu.Item>
            </ContextMenu.Content>
          </ContextMenu.Portal>
        </ContextMenu.Root>
      )}
    </li>
  );
}
