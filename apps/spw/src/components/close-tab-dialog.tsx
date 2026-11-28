import { Save } from "lucide-react";
import { Button } from "./ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "./ui/dialog";
import { Input } from "./ui/input";
import { useState } from "react";
import type { EditorDocument } from "../lib/project";

export function CloseTabDialog({
  document: pendingClose,
  busy: saving,
  onCancel,
  onDiscard,
  onSave,
  trigger,
}: {
  document: EditorDocument;
  busy: boolean;
  trigger: HTMLButtonElement | null;
  onCancel: () => void;
  onDiscard: () => void;
  onSave: (name: string) => Promise<boolean>;
}) {
  const [closeProjectName, setCloseProjectName] = useState(pendingClose.name);
  const [closeError, setCloseError] = useState("");
  async function saveAndCloseTab() {
    try {
      if (await onSave(closeProjectName)) onCancel();
    } catch (error) {
      setCloseError(
        error instanceof Error ? error.message : "Falha ao salvar. A aba continua aberta.",
      );
    }
  }
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !saving) onCancel();
      }}
    >
      <DialogContent
        showCloseButton={!saving}
        onCloseAutoFocus={(event) => {
          if (trigger?.isConnected) {
            event.preventDefault();
            trigger.focus();
          }
        }}
      >
        <DialogHeader>
          <DialogTitle>Salvar alterações antes de fechar?</DialogTitle>
          <DialogDescription>
            {pendingClose?.name.trim()
              ? `O projeto “${pendingClose.name.trim()}”`
              : "O projeto sem nome"}{" "}
            tem alterações não salvas.
          </DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void saveAndCloseTab();
          }}
        >
          {pendingClose && !pendingClose.name.trim() && (
            <label className="grid gap-1.5 text-sm">
              Nome do projeto
              <Input
                value={closeProjectName}
                disabled={saving}
                onChange={(event) => setCloseProjectName(event.target.value)}
              />
            </label>
          )}
          {closeError && (
            <p role="alert" className="text-sm text-destructive">
              {closeError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={() => onCancel()}>
              Cancelar
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={saving}
              onClick={() => {
                onDiscard();
                onCancel();
              }}
            >
              Fechar sem salvar
            </Button>
            <Button type="submit" disabled={saving || !closeProjectName.trim()}>
              <Save />
              {saving ? "Salvando…" : "Salvar e fechar"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
