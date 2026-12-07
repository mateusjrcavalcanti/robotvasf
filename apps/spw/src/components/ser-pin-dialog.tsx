import { KeyRound, Plug, Clock3 } from "lucide-react";
import { useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import {
  Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter,
  DialogHeader, DialogTitle,
} from "./ui/dialog";

export function SerPinDialog({ onConfirm, onCancel }: {
  onConfirm: (pin: string) => void;
  onCancel: () => void;
}) {
  const [pin, setPin] = useState("");
  const valid = /^\d{4}$/.test(pin);
  return (
    <Dialog open onOpenChange={open => { if (!open) onCancel(); }}>
      <DialogContent onInteractOutside={event => event.preventDefault()}>
        <DialogHeader icon={KeyRound}>
          <DialogTitle>Conectar ao dispositivo</DialogTitle>
          <DialogDescription>
            Digite o PIN de quatro dígitos exibido na tela do SER. Você pode alternar
            entre as janelas para consultá-lo. O PIN expira em dois minutos.
          </DialogDescription>
        </DialogHeader>
        <form className="flex min-h-0 flex-1 flex-col" onSubmit={event => {
          event.preventDefault();
          if (valid) onConfirm(pin);
        }}>
          <DialogBody className="space-y-4">
          <div className="spw-dialog-card">
          <label className="grid gap-2 text-sm font-medium">
            PIN do dispositivo
            <Input
              autoFocus inputMode="numeric" autoComplete="one-time-code"
              maxLength={4} pattern="[0-9]{4}" required value={pin}
              onChange={event => setPin(event.target.value.replace(/\D/g, "").slice(0, 4))}
              className="h-14 text-center font-mono text-2xl tracking-[.75em]"
            />
          </label>
          </div>
          <p className="flex items-center gap-2 text-xs text-muted-foreground"><Clock3 className="size-4" />O PIN expira em dois minutos. Consulte a tela do SER.</p>
          </DialogBody>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onCancel}>Cancelar</Button>
            <Button type="submit" disabled={!valid}><Plug />Conectar</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
