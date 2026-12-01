"use client";

import type { LucideIcon } from "lucide-react";
import {
  ArrowLeft,
  Home,
} from "lucide-react";

import { levelClasses } from "../../lib/kiosk/status";
import type {
  BluetoothDevice,
  LogLevel,
  RemoteTransportStatus,
  ScreenId,
  StatusLevel,
  SystemStatus,
  WifiNetwork,
} from "../../lib/kiosk/types";
import { cn } from "../../lib/utils";


// ---------------------------------------------------------------------------
// SideNavigationRail — navegação lateral curta, inspirada em controles móveis.
// ---------------------------------------------------------------------------
export function SideNavigationRail({
  onBack,
  onHome,
  canGoBack,
}: {
  onBack: () => void;
  onHome: () => void;
  canGoBack: boolean;
}) {
  return (
    <nav className="border-border bg-card/85 pointer-events-auto absolute top-1/2 right-3 md:right-6 z-40 flex -translate-y-1/2 flex-col gap-2 md:gap-4 rounded-2xl md:rounded-3xl border p-2 md:p-3 shadow-xl backdrop-blur">
      <button
        type="button"
        onClick={onBack}
        disabled={!canGoBack}
        aria-label="Voltar"
        className="bg-secondary/70 text-foreground flex size-11 md:size-14 lg:size-18 items-center justify-center rounded-xl md:rounded-2xl transition active:scale-90 disabled:opacity-35"
      >
        <ArrowLeft className="size-5 md:size-7 lg:size-9" aria-hidden />
      </button>
      <button
        type="button"
        onClick={onHome}
        aria-label="Inicio"
        className="bg-primary text-primary-foreground flex size-11 md:size-14 lg:size-18 items-center justify-center rounded-xl md:rounded-2xl transition active:scale-90"
      >
        <Home className="size-5 md:size-7 lg:size-9" aria-hidden />
      </button>
    </nav>
  );
}

const backendMeta: Record<SystemStatus["backend"], { level: StatusLevel; label: string }> = {
  connected: { level: "ok", label: "Operacional" },
  connecting: { level: "warn", label: "Conectando" },
  disconnected: { level: "idle", label: "Offline" },
  error: { level: "err", label: "Erro" },
};

const logMeta: Record<LogLevel, { level: StatusLevel; label: string }> = {
  info: { level: "ok", label: "ok" },
  debug: { level: "idle", label: "debug" },
  warn: { level: "warn", label: "warn" },
  error: { level: "err", label: "erro" },
};

// ---------------------------------------------------------------------------
// KioskHomeScreen — exibe o wallpaper.png em tela cheia na home do SER.
// ---------------------------------------------------------------------------
export function KioskHomeScreen({
  system,
  wifi,
  bluetoothConnected,
  deviceName,
  pairingConnected,
  lastLogLevel,
  servicesSummary,
  remoteTransports,
  onPair,
  onNavigate,
  onOpenTransportDetails,
}: {
  system?: SystemStatus;
  wifi?: WifiNetwork;
  bluetoothConnected?: BluetoothDevice[];
  deviceName?: string;
  pairingConnected?: boolean;
  lastLogLevel?: LogLevel;
  servicesSummary?: { total: number; running: number; failed: number };
  remoteTransports?: RemoteTransportStatus[];
  onPair?: () => void;
  onNavigate?: (screen: ScreenId) => void;
  onOpenTransportDetails?: (transportId: RemoteTransportStatus["id"]) => void;
}) {
  return (
    <div
      className="relative h-full w-full overflow-hidden select-none bg-[#181825] bg-cover bg-center bg-no-repeat"
      style={{ backgroundImage: `url("${import.meta.env.BASE_URL}wallpaper.png")` }}
    >
      <img
        src={import.meta.env.BASE_URL + "wallpaper.png"}
        alt="SER Wallpaper"
        className="h-full w-full object-cover object-center"
        onError={(e) => {
          const target = e.currentTarget;
          if (!target.dataset.fallback) {
            target.dataset.fallback = "true";
            target.src = import.meta.env.BASE_URL + "wallpaper.png";
          } else {
            target.style.display = "none";
          }
        }}
      />
    </div>
  );
}

function transportLevel(transport?: RemoteTransportStatus): StatusLevel {
  if (!transport || !transport.running) return "idle";
  if (transport.connected || transport.available || transport.announced) return "ok";
  if (transport.reason) return "err";
  return "warn";
}

function StatusAction({
  icon: Icon,
  ariaLabel,
  value,
  level,
  onClick,
  className,
}: {
  icon: LucideIcon;
  ariaLabel: string;
  value: string;
  level: StatusLevel;
  onClick?: () => void;
  className?: string;
}) {
  const c = levelClasses[level];
  return (
    <button
      type="button"
      disabled={!onClick}
      aria-label={`${ariaLabel}: ${value}`}
      onClick={onClick}
      className={cn(
        "flex h-10 w-full items-center gap-2.5 px-1.5 text-left transition active:scale-[0.98] disabled:active:scale-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
        className,
      )}
    >
      <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-lg", c.softBg)}>
        <Icon className="size-4" aria-hidden />
      </span>
      <span className="min-w-0 flex-1 truncate text-sm font-semibold">{value}</span>
    </button>
  );
}
