"use client";

import { useEffect, useState } from "react";
import {
  Bluetooth,
  Cpu,
  MemoryStick,
  Thermometer,
  Wifi,
  WifiOff,
} from "lucide-react";

import { levelClasses } from "../../lib/kiosk/status";
import type {
  BluetoothDevice,
  RemoteTransportStatus,
  ScreenId,
  StatusLevel,
  SystemStatus,
  WifiNetwork,
} from "../../lib/kiosk/types";
import { cn } from "../../lib/utils";

function useClock() {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    setNow(new Date());
    const id = setInterval(() => setNow(new Date()), 1000 * 30);
    return () => clearInterval(id);
  }, []);
  return now;
}

const backendLevel: Record<SystemStatus["backend"], StatusLevel> = {
  connected: "ok",
  connecting: "warn",
  disconnected: "idle",
  error: "err",
};

// ---------------------------------------------------------------------------
// StatusBar — barra superior fixa estilo smartphone.
// ---------------------------------------------------------------------------
export function StatusBar({
  system,
  wifi,
  bluetoothConnected,
  bluetoothStatus,
  onNavigate,
  remoteTransports = [],
  onOpenTransportDetails,
  servicesSummary,
}: {
  system: SystemStatus;
  wifi?: WifiNetwork;
  bluetoothConnected: BluetoothDevice[];
  bluetoothStatus?: { enabled?: boolean; discoverable?: boolean; acceptingConnections?: boolean };
  onNavigate?: (screen: ScreenId) => void;
  remoteTransports?: RemoteTransportStatus[];
  onOpenTransportDetails?: (transportId: RemoteTransportStatus["id"]) => void;
  servicesSummary?: { total: number; running: number; failed: number };
}) {
  const now = useClock();
  const time = now
    ? now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })
    : "--:--";

  const beLevel = backendLevel[system.backend];

  return (
    <div className="border-border bg-card/85 flex h-11 md:h-12 lg:h-14 items-center justify-between gap-2 md:gap-3 lg:gap-4 border-b px-3 md:px-5 lg:px-6 py-1.5 backdrop-blur shrink-0 select-none">
      {/* Esquerda: hostname + estado online */}
      <div className="flex min-w-0 items-center gap-2 md:gap-2.5">
        <span
          className={cn(
            "size-2 md:size-2.5 lg:size-3 shrink-0 rounded-full",
            system.online ? levelClasses.ok.dot : levelClasses.err.dot,
          )}
          aria-hidden
        />
        <div className="min-w-0">
          <span className="block max-w-28 md:max-w-40 lg:max-w-56 truncate font-mono text-xs md:text-sm lg:text-base font-medium">
            {system.hostname}
          </span>
          {system.ip ? (
            <span className="text-muted-foreground block max-w-28 md:max-w-40 lg:max-w-56 truncate text-[10px] md:text-xs">
              {system.ip}
            </span>
          ) : null}
        </div>
      </div>

      {/* Direita: conectividade + energia + hora */}
      <div className="flex min-w-0 items-center gap-2 md:gap-3 lg:gap-4">
        {/* Bluetooth (à esquerda do Wi-Fi) */}
        {(() => {
          const connectedDevice = bluetoothConnected.find((d) => d.connected);
          const pairedDevice = bluetoothConnected.find((d) => d.paired);
          const hasDevices = bluetoothConnected.length > 0;
          const isEnabled = bluetoothStatus?.enabled ?? true;
          const isDiscoverable = bluetoothStatus?.discoverable ?? true;

          const btColor = connectedDevice
            ? "text-ok"
            : pairedDevice
              ? "text-info"
              : isEnabled || isDiscoverable
                ? "text-info"
                : hasDevices
                  ? "text-warn"
                  : "text-err";

          const deviceName =
            connectedDevice?.name ||
            pairedDevice?.name ||
            (hasDevices ? bluetoothConnected[0]?.name : null);

          const displayLabel = deviceName || (isEnabled ? "Pronto" : "Desativado");

          return (
            <button
              type="button"
              onClick={() => onNavigate?.("bluetooth")}
              className={cn("flex min-w-0 items-center gap-1 hover:opacity-80 active:scale-95", btColor)}
              title={
                connectedDevice
                  ? `Bluetooth: Conectado a ${connectedDevice.name}`
                  : pairedDevice
                    ? `Bluetooth: Pareado com ${pairedDevice.name}`
                    : isEnabled
                      ? "Bluetooth: Ativo e Visível (Pronto para pareamento automático)"
                      : "Bluetooth: Desativado"
              }
            >
              <Bluetooth className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-hidden />
              <span className="max-w-20 md:max-w-32 lg:max-w-44 truncate text-xs md:text-sm font-medium">{displayLabel}</span>
            </button>
          );
        })()}

        {/* Wi-Fi */}
        {(() => {
          const signal = wifi?.signal ?? 0;
          const wifiColor = !wifi
            ? "text-err"
            : signal >= 60
              ? "text-ok"
              : signal >= 30
                ? "text-info"
                : "text-warn";
          return (
            <button
              type="button"
              onClick={() => onNavigate?.("wifi")}
              className={cn("flex min-w-0 items-center gap-1 hover:opacity-80 active:scale-95", wifiColor)}
              title={wifi ? `Wi-Fi: ${wifi.ssid} (${Math.round(signal)}%)` : "Configurar Wi-Fi (Desconectado)"}
            >
              {wifi ? (
                <>
                  <Wifi className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-hidden />
                  <span className="max-w-20 md:max-w-32 lg:max-w-44 truncate text-xs md:text-sm font-medium">{wifi.ssid}</span>
                </>
              ) : (
                <>
                  <WifiOff className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-label="Wi-Fi desconectado" />
                  <span className="text-xs md:text-sm font-medium">Wi-Fi</span>
                </>
              )}
            </button>
          );
        })()}

        {/* CPU rápido */}
        {(() => {
          const cpuColor = system.cpu >= 85 ? "text-err" : system.cpu >= 60 ? "text-warn" : "text-ok";
          return (
            <button
              type="button"
              onClick={() => onNavigate?.("diagnostics")}
              className={cn("flex items-center gap-1 hover:opacity-80 active:scale-95", cpuColor)}
              title={`Uso de CPU: ${Number.isFinite(system.cpu) ? `${Math.round(system.cpu)}%` : "—"}`}
            >
              <Cpu className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-hidden />
              <span className="text-xs md:text-sm font-medium">{Number.isFinite(system.cpu) ? `${Math.round(system.cpu)}%` : "—"}</span>
            </button>
          );
        })()}

        {/* Memória rápida */}
        {(() => {
          const memColor = system.memory >= 90 ? "text-err" : system.memory >= 70 ? "text-warn" : "text-ok";
          return (
            <button
              type="button"
              onClick={() => onNavigate?.("diagnostics")}
              className={cn("flex items-center gap-1 hover:opacity-80 active:scale-95", memColor)}
              title={`Uso de memória: ${Number.isFinite(system.memory) ? `${Math.round(system.memory)}%` : "—"}`}
            >
              <MemoryStick className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-hidden />
              <span className="text-xs md:text-sm font-medium">{Number.isFinite(system.memory) ? `${Math.round(system.memory)}%` : "—"}</span>
            </button>
          );
        })()}

        {/* Temperatura */}
        {(() => {
          const tempColor = system.temperature >= 75 ? "text-err" : system.temperature >= 60 ? "text-warn" : "text-ok";
          return (
            <span
              className={cn("flex items-center gap-1", tempColor)}
              title={`Temperatura CPU: ${Number.isFinite(system.temperature) ? `${Math.round(system.temperature)}°` : "—"}C`}
            >
              <Thermometer className="size-4 md:size-[18px] lg:size-5 shrink-0" aria-hidden />
              <span className="text-xs md:text-sm font-medium">{Number.isFinite(system.temperature) ? `${Math.round(system.temperature)}°` : "—"}</span>
            </span>
          );
        })()}

        {/* Hora */}
        <span className="font-mono text-xs md:text-sm lg:text-base font-semibold tabular-nums ml-1">{time}</span>
      </div>
    </div>
  );
}
