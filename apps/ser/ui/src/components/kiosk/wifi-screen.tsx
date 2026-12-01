"use client";

import { useCallback, useState } from "react";
import { Eye, EyeOff, Lock, RefreshCw, Wifi } from "lucide-react";

import type { WifiNetwork } from "../../lib/kiosk/types";

import { WifiRow } from "./cards";
import { TouchKeyboard } from "./touch-keyboard";
import { BottomSheet, ScreenHeader } from "./ui";
import { PageControls, usePagedItems } from "./pagination";

export function WifiScreen({
  networks,
  scanning,
  connectingId,
  onBack,
  onRefresh,
  onConnect,
  onForget,
}: {
  networks: WifiNetwork[];
  scanning: boolean;
  connectingId: string | null;
  onBack: () => void;
  onRefresh: () => void;
  onConnect: (id: string, password?: string) => void;
  onForget: (id: string) => void;
}) {
  const paging = usePagedItems(networks, 6);
  const [target, setTarget] = useState<WifiNetwork | null>(null);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [shift, setShift] = useState(false);

  const startConnect = (network: WifiNetwork) => {
    if (network.secured && !network.saved) {
      setTarget(network);
      setPassword("");
      setShowPassword(false);
      setShift(false);
    } else {
      onConnect(network.id);
    }
  };

  const submit = () => {
    if (target) {
      onConnect(target.id, password);
      setTarget(null);
    }
  };

  const onKeyboardKey = useCallback((key: string) => {
    if (key === "BACKSPACE") {
      setPassword((prev) => prev.slice(0, -1));
    } else {
      setPassword((prev) => (prev + key).slice(0, 64));
    }
  }, []);

  const closeSheet = () => {
    setTarget(null);
  };

  return (
    <div className="flex h-full flex-col">
      <ScreenHeader
        title="Wi-Fi"
        subtitle={scanning ? "Buscando redes..." : `${networks.length} redes`}
        icon={Wifi}
        onBack={onBack}
        action={
          <button
            type="button"
            onClick={onRefresh}
            disabled={scanning}
            aria-label="Atualizar busca"
            className="bg-secondary/60 flex size-10 items-center justify-center rounded-full transition active:scale-90 disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <RefreshCw className={`size-5 ${scanning ? "animate-spin" : ""}`} aria-hidden />
          </button>
        }
      />

      <div className="grid min-h-0 flex-1 grid-cols-2 content-start gap-2 p-3">
        {paging.items.map((network) => (
          <WifiRow
            key={network.id}
            network={network}
            onConnect={startConnect}
            onForget={onForget}
            connecting={connectingId === network.id}
          />
        ))}
      </div>

      <div className="px-3 pb-2"><PageControls {...paging} label="Redes Wi-Fi" /></div>
      <BottomSheet
        className="max-w-[688px] p-3"
        open={target !== null}
        onClose={() => setTarget(null)}
        title={`Conectar a ${target?.ssid ?? ""}`}
      >
        <form className="grid grid-cols-[220px_minmax(0,1fr)] items-start gap-3" onSubmit={event => { event.preventDefault(); submit(); }}>
          <div className="grid gap-3">
            <label className="grid gap-2 text-xs text-muted-foreground">
              <span className="flex items-center gap-1"><Lock className="size-4" aria-hidden />Senha da rede</span>
              <div className="relative">
                <input type={showPassword ? "text" : "password"} value={password} maxLength={64}
                  onChange={event => setPassword(event.target.value)} autoFocus autoComplete="current-password"
                  className="h-11 w-full rounded-xl border border-border bg-input pl-3 pr-10 text-sm text-foreground outline-none focus:border-primary" />
                <button type="button" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? "Ocultar senha" : "Mostrar senha"}
                  className="absolute right-1 top-1 flex size-9 items-center justify-center rounded-lg">
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </label>
            <button type="submit" disabled={!password.length}
              className="h-11 rounded-xl bg-primary text-sm font-medium text-primary-foreground disabled:opacity-40">Conectar</button>
            <button type="button" onClick={closeSheet} className="h-11 rounded-xl bg-secondary/60 text-sm font-medium">Cancelar</button>
          </div>
          <TouchKeyboard onKey={onKeyboardKey} shift={shift} onToggleShift={() => setShift(value => !value)} />
        </form>
      </BottomSheet>
    </div>
  );
}
