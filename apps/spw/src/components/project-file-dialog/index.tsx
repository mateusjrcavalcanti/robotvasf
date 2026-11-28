import { FolderOpen, Save, X } from "lucide-react";
import { Button } from "../ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import { Input } from "../ui/input";
import { useState } from "react";
import type { RobotProject } from "../../lib/project";
import { ProjectTile } from "./project-tile";

type ProjectFileDialogProps = {
  mode: "open" | "save";
  name: string;
  projects: RobotProject[];
  busy: boolean;
  onClose: () => void;
  onOpen: (project: RobotProject) => void;
  onSave: (name: string) => Promise<boolean>;
  onRename: (project: RobotProject, name: string) => Promise<boolean>;
  onDuplicate: (project: RobotProject) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
};
export function ProjectFileDialog({
  mode,
  name: initialName,
  projects,
  busy: saving,
  onClose,
  onOpen,
  onSave,
  onRename,
  onDuplicate,
  onDelete,
}: ProjectFileDialogProps) {
  const savingAs = mode === "save";
  const [name, setName] = useState(initialName);
  const [rename, setRename] = useState<{ id: string; name: string } | null>(null);
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [libraryError, setLibraryError] = useState("");
  const [fileDialogElement, setFileDialogElement] = useState<HTMLDivElement | null>(null);
  async function perform(action: () => Promise<boolean>, done?: () => void) {
    setLibraryError("");
    try {
      if (await action()) done?.();
    } catch (error) {
      setLibraryError(error instanceof Error ? error.message : "Falha ao concluir operação.");
    }
  }
  const save = () => perform(() => onSave(name), onClose);
  const renameProject = (project: RobotProject, name: string) =>
    perform(
      () => onRename(project, name),
      () => setRename(null),
    );
  const removeProject = (project: RobotProject) =>
    perform(
      () => onDelete(project.id),
      () => setPendingDelete(null),
    );
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !saving) onClose();
      }}
    >
      <DialogContent
        ref={setFileDialogElement}
        showCloseButton={false}
        className="max-h-[calc(100dvh-2rem)] min-h-[min(36rem,calc(100dvh-2rem))] max-w-[min(60rem,calc(100dvw-2rem))] grid-rows-[auto_minmax(0,1fr)_auto] gap-0 overflow-hidden p-0 shadow-2xl sm:max-w-[min(60rem,calc(100dvw-2rem))]"
      >
        <DialogHeader className="relative border-b border-border bg-muted/40 px-12 py-3 text-center">
          <DialogClose
            aria-label="Fechar janela"
            title="Fechar janela"
            disabled={saving}
            className="absolute right-4 top-3 grid size-5 place-items-center rounded-full border border-red-700/30 bg-[var(--file-close-bg)] text-[var(--file-close-foreground)] outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
          >
            <X aria-hidden="true" className="size-3" />
          </DialogClose>
          <DialogTitle className="text-sm">{savingAs ? "Salvar" : "Abrir"}</DialogTitle>
          <DialogDescription className="sr-only">
            Projetos armazenados neste navegador.
          </DialogDescription>
        </DialogHeader>
        <div className="grid min-h-0 grid-cols-1 grid-rows-[auto_minmax(0,1fr)] sm:grid-cols-[13rem_minmax(0,1fr)] sm:grid-rows-[minmax(0,1fr)]">
          <aside
            className="border-b border-border bg-muted/35 p-2.5 sm:border-r sm:border-b-0"
            aria-label="Locais"
          >
            <p className="hidden px-2 pb-2 text-xs font-medium text-muted-foreground sm:block">
              Locais
            </p>
            <div className="flex items-center gap-2 whitespace-nowrap rounded-md bg-accent px-2 py-1.5 text-sm font-medium text-accent-foreground">
              <FolderOpen className="size-4" />
              Neste navegador
            </div>
          </aside>
          <div className="min-h-0 min-w-0 overflow-y-auto">
            {projects.length === 0 ? (
              <p className="p-6 text-sm text-muted-foreground">
                Nenhum projeto salvo neste navegador.
              </p>
            ) : (
              <ul
                className="grid grid-cols-[repeat(auto-fill,minmax(6.75rem,1fr))] content-start gap-3 p-4"
                aria-label="Projetos salvos"
              >
                {[...projects]
                  .sort(
                    (first, second) => Date.parse(second.updatedAt) - Date.parse(first.updatedAt),
                  )
                  .map((project) => (
                    <ProjectTile
                      key={project.id}
                      project={project}
                      savingAs={savingAs}
                      disabled={saving}
                      portal={fileDialogElement}
                      onOpen={() => {
                        onOpen(project);
                        onClose();
                      }}
                      onRename={() => {
                        setRename({ id: project.id, name: project.name });
                        setPendingDelete(null);
                        setLibraryError("");
                      }}
                      onDelete={() => {
                        setPendingDelete(project.id);
                        setRename(null);
                        setLibraryError("");
                      }}
                      onDuplicate={() => void perform(() => onDuplicate(project))}
                    />
                  ))}
              </ul>
            )}
          </div>
        </div>
        <footer className="space-y-2 border-t border-border bg-muted/30 px-4 py-3">
          {!savingAs && rename && (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                const project = projects.find(({ id }) => id === rename.id);
                if (project) void renameProject(project, rename.name);
              }}
            >
              <label className="grid min-w-0 flex-1 gap-1 text-sm">
                Novo nome
                <Input
                  value={rename.name}
                  disabled={saving}
                  onChange={(event) => setRename({ ...rename, name: event.target.value })}
                />
              </label>
              <Button
                type="button"
                variant="outline"
                disabled={saving}
                onClick={() => setRename(null)}
              >
                Cancelar
              </Button>
              <Button type="submit" disabled={saving || !rename.name.trim()}>
                Renomear
              </Button>
            </form>
          )}
          {!savingAs && pendingDelete && (
            <div className="flex flex-wrap items-center gap-2">
              <p className="mr-auto text-sm">
                Excluir “{projects.find(({ id }) => id === pendingDelete)?.name}”?
              </p>
              <Button
                variant="outline"
                size="sm"
                disabled={saving}
                onClick={() => setPendingDelete(null)}
              >
                Cancelar
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={saving}
                onClick={() => {
                  const project = projects.find(({ id }) => id === pendingDelete);
                  if (project) void removeProject(project);
                }}
              >
                Excluir
              </Button>
            </div>
          )}
          {savingAs && (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                void save();
              }}
            >
              <label className="grid min-w-0 flex-1 gap-1 text-sm">
                Salvar como
                <Input
                  value={name}
                  disabled={saving}
                  placeholder="Projeto sem nome"
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <Button type="button" variant="outline" disabled={saving} onClick={() => onClose()}>
                Cancelar
              </Button>
              <Button type="submit" disabled={!name.trim() || saving}>
                <Save />
                Salvar
              </Button>
            </form>
          )}
          {!savingAs && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs text-muted-foreground">
                {projects.length} {projects.length === 1 ? "projeto" : "projetos"}
              </span>
            </div>
          )}
          {libraryError && (
            <p role="alert" className="text-sm text-destructive">
              {libraryError}
            </p>
          )}
        </footer>
      </DialogContent>
    </Dialog>
  );
}
