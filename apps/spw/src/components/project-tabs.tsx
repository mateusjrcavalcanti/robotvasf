import { Pencil, Plus, Save, X } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { useState } from "react";
import { isDocumentDirty, type EditorDocument } from "../lib/project";

type ProjectTabsProps = {
  documents: EditorDocument[];
  selectedId: string;
  disabled: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onSave: (id: string) => void;
  onClose: (document: EditorDocument, trigger: HTMLButtonElement) => void;
  onRename: (id: string, name: string) => Promise<boolean>;
};
export function ProjectTabs({
  documents: tabs,
  selectedId: selectedTab,
  disabled: saving,
  onSelect,
  onSave,
  onNew: newProject,
  onClose: requestCloseTab,
  onRename,
}: ProjectTabsProps) {
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null);
  const [error, setError] = useState("");
  return (
    <nav
      aria-label="Abas de projetos"
      className="pt-2 flex min-w-0 items-end gap-1 overflow-x-auto bg-card px-2 shadow-[inset_0_-1px_0_var(--border)]"
    >
      {error && (
        <span role="alert" className="text-sm text-destructive">
          {error}
        </span>
      )}
      {tabs.map((tab) => {
        const selected = tab.id === selectedTab;
        const title = tab.name.trim() || "Sem nome";
        const tabName = editing?.id === tab.id ? editing.name : null;
        const setTabName = (name: string | null) => {
          setEditing(name === null ? null : { id: tab.id, name });
          setError("");
        };
        const renameActiveTab = async () => {
          try {
            if (tabName && (await onRename(tab.id, tabName))) setEditing(null);
          } catch (error) {
            setError(error instanceof Error ? error.message : "Falha ao renomear.");
          }
        };
        const unsaved = isDocumentDirty(tab);
        return (
          <div
            key={tab.id}
            className={`group flex shrink-0 items-center rounded-t-md border px-0.5 ${selected ? "border-border border-b-transparent bg-(--blockly-workspace)" : "border-transparent text-muted-foreground hover:bg-interaction-hover"}`}
          >
            {selected && tabName !== null ? (
              <form
                className="flex items-center gap-1"
                onSubmit={(event) => {
                  event.preventDefault();
                  void renameActiveTab();
                }}
                onKeyDown={(event) => {
                  if (event.key === "Escape" && !saving) setTabName(null);
                }}
              >
                <Input
                  autoFocus
                  onFocus={(event) => event.currentTarget.select()}
                  className="h-7 w-36"
                  aria-label="Nome da aba ativa"
                  value={tabName}
                  disabled={saving}
                  onChange={(event) => setTabName(event.target.value)}
                />
                <Button
                  type="submit"
                  size="icon"
                  variant="ghost"
                  className="size-7"
                  aria-label="Confirmar nome"
                  disabled={saving || !tabName.trim()}
                >
                  <Save />
                </Button>
              </form>
            ) : (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-current={selected ? "page" : undefined}
                  disabled={saving}
                  onClick={() => onSelect(tab.id)}
                >
                  <span className="max-w-48 truncate">{title}</span>
                </Button>
                {selected && (
                  <Button
                    size="icon"
                    variant="ghost"
                    className="size-7 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 pointer-coarse:opacity-100"
                    aria-label="Editar nome do projeto atual"
                    title="Editar nome"
                    disabled={saving}
                    onClick={() => setTabName(tab.name)}
                  >
                    <Pencil />
                  </Button>
                )}
              </>
            )}
            {unsaved && (
              <Button
                size="icon"
                variant="ghost"
                className="size-7 shrink-0 text-amber-600 dark:text-amber-400"
                aria-label={`Salvar alterações de ${title}`}
                title="Alterações não salvas — salvar projeto"
                disabled={saving}
                onClick={() => onSave(tab.id)}
              >
                <Save aria-hidden="true" />
              </Button>
            )}
            <Button
              size="icon"
              variant="ghost"
              className="size-7"
              aria-label={`Fechar aba ${title}`}
              disabled={saving}
              onClick={(event) => requestCloseTab(tab, event.currentTarget)}
            >
              <X />
            </Button>
          </div>
        );
      })}
      <Button
        size="icon"
        variant="ghost"
        className="mb-px size-8"
        aria-label="Nova aba"
        disabled={saving}
        onClick={newProject}
      >
        <Plus />
      </Button>
    </nav>
  );
}
