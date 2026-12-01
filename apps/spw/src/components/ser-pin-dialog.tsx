import { useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter,
  DialogHeader, DialogTitle,
} from "./ui/dialog";

export function SerPinDialog({ onConfirm, onCancel }: {
  onConfirm: (pin: string) => void;
  onCancel: () => void;
}) {
  const [pin, setPin] = useState("");
  const valid = /^\d{6}$/.test(pin);
  return (
    <Dialog open onOpenChange={open => { if (!open) onCancel(); }}>
      <DialogContent onInteractOutside={event => event.preventDefault()}>
        <DialogHeader>
          <DialogTitle>Conectar ao dispositivo</DialogTitle>
          <DialogDescription>
            Digite o PIN de seis dígitos exibido na tela do SER. Você pode alternar
            entre as janelas para consultá-lo. O PIN expira em dois minutos.
          </DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={event => {
          event.preventDefault();
          if (valid) onConfirm(pin);
        }}>
          <label className="grid gap-1.5 text-sm">
            PIN do dispositivo
            <Input
              autoFocus inputMode="numeric" autoComplete="one-time-code"
              maxLength={6} pattern="[0-9]{6}" required value={pin}
              onChange={event => setPin(event.target.value.replace(/\D/g, "").slice(0, 6))}
              className="text-center font-mono text-xl tracking-widest"
            />
          </label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onCancel}>Cancelar</Button>
            <Button type="submit" disabled={!valid}>Conectar</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
