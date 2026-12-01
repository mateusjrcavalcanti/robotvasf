'use client'

import { useEffect } from 'react'
import type { LucideIcon } from 'lucide-react'
import { ChevronLeft, X } from 'lucide-react'
import type { ReactNode } from 'react'

import { levelClasses } from '../../lib/kiosk/status'
import type { StatusLevel } from '../../lib/kiosk/types'
import { cn } from '../../lib/utils'

// ---------------------------------------------------------------------------
// StatusPill — etiqueta compacta colorida com bolinha de estado.
// ---------------------------------------------------------------------------
export function StatusPill({
  level,
  label,
  icon: Icon,
  className,
}: {
  level: StatusLevel
  label: string
  icon?: LucideIcon
  className?: string
}) {
  const c = levelClasses[level]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium',
        c.softBg,
        c.border,
        className,
      )}
    >
      {Icon ? (
        <Icon className="size-3.5" aria-hidden />
      ) : (
        <span className={cn('size-2 rounded-full', c.dot)} aria-hidden />
      )}
      {label}
    </span>
  )
}

// ---------------------------------------------------------------------------
// MetricTile — bloco pequeno de métrica (CPU, temperatura, etc.).
// ---------------------------------------------------------------------------
export function MetricTile({
  icon: Icon,
  label,
  value,
  unit,
  level = 'info',
  compact = false,
}: {
  icon: LucideIcon
  label: string
  value: string | number
  unit?: string
  level?: StatusLevel
  compact?: boolean
}) {
  const c = levelClasses[level]
  return (
    <div className={cn("flex flex-col gap-1 rounded-xl bg-secondary/60", compact ? "p-2" : "p-3")}>
      <div className="flex items-center gap-1.5 text-muted-foreground">
        <Icon className={cn('size-4', c.text)} aria-hidden />
        <span className="text-xs">{label}</span>
      </div>
      <div className="text-lg font-semibold leading-none">
        {value}
        {unit ? <span className="ml-0.5 text-sm font-normal text-muted-foreground">{unit}</span> : null}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// ActionIconButton — botão touch-friendly com ícone e rótulo.
// ---------------------------------------------------------------------------
export function ActionIconButton({
  icon: Icon,
  label,
  onClick,
  level = 'info',
  variant = 'soft',
  className,
}: {
  icon: LucideIcon
  label: string
  onClick?: () => void
  level?: StatusLevel
  variant?: 'soft' | 'solid'
  className?: string
}) {
  const c = levelClasses[level]
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex min-w-16 flex-col items-center gap-1.5 rounded-2xl px-3 py-3 text-center transition active:scale-95',
        variant === 'solid' ? c.bg : cn(c.softBg, 'border', c.border),
        className,
      )}
    >
      <Icon className="size-6" aria-hidden />
      <span className="text-xs font-medium leading-tight">{label}</span>
    </button>
  )
}

// ---------------------------------------------------------------------------
// ScreenHeader — cabeçalho de tela com voltar + ação opcional.
// ---------------------------------------------------------------------------
export function ScreenHeader({
  title,
  subtitle,
  icon: Icon,
  onBack,
  action,
}: {
  title: string
  subtitle?: string
  icon?: LucideIcon
  onBack?: () => void
  action?: ReactNode
}) {
  return (
    <header className="flex items-center gap-3 border-b border-border px-4 py-3">
      {onBack ? (
        <button
          type="button"
          onClick={onBack}
          aria-label="Voltar"
          className="flex size-10 shrink-0 items-center justify-center rounded-full bg-secondary/60 transition active:scale-90"
        >
          <ChevronLeft className="size-5" aria-hidden />
        </button>
      ) : null}
      <div className="flex min-w-0 flex-1 items-center gap-2">
        {Icon ? <Icon className="size-5 shrink-0 text-primary" aria-hidden /> : null}
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold leading-tight">{title}</h1>
          {subtitle ? <p className="truncate text-xs text-muted-foreground">{subtitle}</p> : null}
        </div>
      </div>
      {action}
    </header>
  )
}

// ---------------------------------------------------------------------------
// ConfirmDialog — modal de confirmacao para acoes destrutivas.
// ---------------------------------------------------------------------------
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel,
  confirmLevel = 'err',
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  confirmLevel?: StatusLevel
  onConfirm: () => void
  onCancel: () => void
}) {
  const c = levelClasses[confirmLevel]
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])

  if (!open) return null

  return (
    <div className="absolute inset-0 z-50 flex items-center justify-center">
      <button type="button" aria-label="Fechar" onClick={onCancel} className="absolute inset-0 bg-black/60 backdrop-blur-sm" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative mx-4 w-full max-w-xs rounded-2xl border border-border bg-popover p-5 shadow-2xl"
      >
        <h3 className="mb-2 text-base font-semibold">{title}</h3>
        <p className="mb-5 text-sm text-muted-foreground">{message}</p>
        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl bg-secondary/60 py-3 font-medium transition active:scale-95"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={cn('rounded-xl py-3 font-medium text-primary-foreground transition active:scale-95', c.bg)}
          >
            {confirmLabel ?? 'Confirmar'}
          </button>
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// BottomSheet — modal deslizante para telas pequenas / touch.
// ---------------------------------------------------------------------------
export function BottomSheet({
  open,
  onClose,
  title,
  children,
  className,
}: {
  open: boolean
  onClose: () => void
  title?: string
  children: ReactNode
  className?: string
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="absolute inset-0 z-50 flex items-end justify-center sm:items-center">
      <button
        type="button"
        aria-label="Fechar"
        onClick={onClose}
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={cn("relative w-full max-w-md rounded-t-3xl border border-border bg-popover p-5 shadow-2xl sm:rounded-3xl", className)}
      >
        <div className="mx-auto mb-4 h-1.5 w-10 rounded-full bg-border sm:hidden" aria-hidden />
        {title ? (
          <div className="mb-4 flex items-center justify-between">
            <h2 className="min-w-0 truncate text-lg font-semibold">{title}</h2>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fechar"
              className="flex size-9 items-center justify-center rounded-full bg-secondary/60 transition active:scale-90"
            >
              <X className="size-5" aria-hidden />
            </button>
          </div>
        ) : null}
        {children}
      </div>
    </div>
  )
}
