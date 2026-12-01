'use client'

import type { LucideIcon } from 'lucide-react'
import {
  Gamepad2,
  Headphones,
  Laptop,
  Lock,
  LockOpen,
  Play,
  Radio,
  RefreshCw,
  ScrollText,
  Signal,
  Smartphone,
} from 'lucide-react'
import type { ReactNode } from 'react'

import { levelClasses, levelFromSignal } from '../../lib/kiosk/status'
import type {
  BluetoothDevice,
  ServiceState,
  ServiceStatus,
  StatusLevel,
  WifiNetwork,
} from '../../lib/kiosk/types'
import { cn } from '../../lib/utils'

import { StatusPill } from './ui'

// ---------------------------------------------------------------------------
// ConnectivityCard — cartão de conectividade da home (rede, BT, etc.).
// ---------------------------------------------------------------------------
export function ConnectivityCard({
  icon: Icon,
  title,
  primary,
  level,
  pill,
  onClick,
  footer,
}: {
  icon: LucideIcon
  title: string
  primary: string
  level: StatusLevel
  pill: string
  onClick?: () => void
  footer?: ReactNode
}) {
  const c = levelClasses[level]
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex h-full flex-col justify-between gap-2 rounded-2xl border border-border bg-card p-3 text-left transition active:scale-[0.98]"
    >
      <div className="flex items-center justify-between">
        <div className={cn('flex size-10 items-center justify-center rounded-xl', c.softBg)}>
          <Icon className="size-5" aria-hidden />
        </div>
        <StatusPill level={level} label={pill} />
      </div>
      <div className="min-w-0">
        <div className="text-xs text-muted-foreground">{title}</div>
        <div className="truncate text-base font-semibold">{primary}</div>
      </div>
      {footer}
    </button>
  )
}

// ---------------------------------------------------------------------------
// DeviceListItem — linha de dispositivo Bluetooth/BLE ou rede Wi-Fi.
// ---------------------------------------------------------------------------
const deviceIcons: Record<BluetoothDevice['kind'], LucideIcon> = {
  phone: Smartphone,
  computer: Laptop,
  audio: Headphones,
  input: Gamepad2,
  generic: Radio,
}

export function DeviceListItem({
  device,
  onConnect,
  onDisconnect,
}: {
  device: BluetoothDevice
  onConnect: (id: string) => void
  onDisconnect: (id: string) => void
}) {
  const Icon = deviceIcons[device.kind]
  const level: StatusLevel = device.connected ? 'ok' : device.paired ? 'info' : 'idle'
  return (
    <div className="flex items-center gap-2.5 rounded-xl border border-border bg-card p-2.5">
      <div className={cn('flex size-9 shrink-0 items-center justify-center rounded-xl', levelClasses[level].softBg)}>
        <Icon className="size-5" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span className="truncate text-sm font-medium">{device.name}</span>
          {device.ble ? (
            <span className="shrink-0 rounded bg-info/15 px-1 py-0.5 text-[10px] font-semibold text-info">BLE</span>
          ) : null}
        </div>
        <div className="flex items-center gap-1 whitespace-nowrap text-xs text-muted-foreground">
          <Signal className="size-3.5" aria-hidden />
          {Number.isFinite(device.signal) ? `${device.signal}%` : '—'}
        </div>
      </div>
      {device.connected ? (
        <button
          type="button"
          onClick={() => onDisconnect(device.id)}
          className="shrink-0 rounded-lg bg-err/15 px-2.5 py-2 text-xs font-medium text-err transition active:scale-95"
        >
          Desconectar
        </button>
      ) : (
        <button
          type="button"
          onClick={() => onConnect(device.id)}
          className="shrink-0 rounded-lg bg-info/15 px-2.5 py-2 text-xs font-medium text-info transition active:scale-95"
        >
          Conectar
        </button>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// WifiRow — linha de rede Wi-Fi.
// ---------------------------------------------------------------------------
export function WifiRow({
  network,
  onConnect,
  onForget,
  connecting,
}: {
  network: WifiNetwork
  onConnect: (network: WifiNetwork) => void
  onForget: (id: string) => void
  connecting?: boolean
}) {
  const level = network.connected ? 'ok' : levelFromSignal(network.signal)
  return (
    <div className="flex items-center gap-3 rounded-xl border border-border bg-card p-3">
      <div className={cn('flex size-10 items-center justify-center rounded-xl', levelClasses[level].softBg)}>
        <Signal className="size-5" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span className="truncate font-medium">{network.ssid}</span>
          {network.secured ? (
            <Lock className="size-3.5 text-muted-foreground" aria-hidden />
          ) : (
            <LockOpen className="size-3.5 text-warn" aria-hidden />
          )}
        </div>
        <div className="text-xs text-muted-foreground">
          {network.connected ? 'Conectado' : network.saved ? 'Salva' : 'Disponível'} · {network.signal}%
        </div>
      </div>
      {network.connected ? (
        <StatusPill level="ok" label="Ativa" />
      ) : network.saved ? (
        <button
          type="button"
          onClick={() => onForget(network.id)}
          className="rounded-lg bg-secondary/60 px-3 py-2 text-sm font-medium transition active:scale-95"
        >
          Esquecer
        </button>
      ) : connecting ? (
        <span className="flex items-center gap-1.5 rounded-lg bg-warn/15 px-3 py-2 text-sm font-medium text-warn">
          <RefreshCw className="size-3.5 animate-spin" aria-hidden />
          Conectando
        </span>
      ) : (
        <button
          type="button"
          onClick={() => onConnect(network)}
          className="rounded-lg bg-info/15 px-3 py-2 text-sm font-medium text-info transition active:scale-95"
        >
          Conectar
        </button>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// ServiceRow — linha de serviço do sistema.
// ---------------------------------------------------------------------------
const serviceLevel: Record<ServiceState, StatusLevel> = {
  running: 'ok',
  restarting: 'warn',
  stopped: 'idle',
  failed: 'err',
}

const serviceLabel: Record<ServiceState, string> = {
  running: 'Ativo',
  restarting: 'Reiniciando',
  stopped: 'Parado',
  failed: 'Falhou',
}

export function ServiceRow({
  service,
  onRestart,
  onViewLogs,
}: {
  service: ServiceStatus
  onRestart: (id: string) => void
  onViewLogs: (id: string) => void
}) {
  const level = serviceLevel[service.state]
  return (
    <div className="flex items-center gap-3 rounded-xl border border-border bg-card p-3">
      <span className={cn('size-2.5 shrink-0 rounded-full', levelClasses[level].dot)} aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate font-mono text-sm font-medium">{service.name}</span>
          {service.essential ? (
            <span className="rounded bg-primary/15 px-1.5 py-0.5 text-[10px] font-semibold text-primary">essencial</span>
          ) : null}
        </div>
        <div className="truncate text-xs text-muted-foreground">{service.description}</div>
      </div>
      <StatusPill level={level} label={serviceLabel[service.state]} />
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => onViewLogs(service.id)}
          aria-label={`Ver logs de ${service.name}`}
          className="flex size-9 items-center justify-center rounded-lg bg-secondary/60 transition active:scale-90"
        >
          <ScrollText className="size-4" aria-hidden />
        </button>
        <button
          type="button"
          onClick={() => onRestart(service.id)}
          aria-label={`Reiniciar ${service.name}`}
          className="flex size-9 items-center justify-center rounded-lg bg-secondary/60 transition active:scale-90"
        >
          <Play className="size-4" aria-hidden />
        </button>
      </div>
    </div>
  )
}
