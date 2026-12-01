import type { StatusLevel } from './types'

// Mapeia um nível semântico para as classes Tailwind (usa os tokens funcionais
// definidos em globals.css: ok / warn / err / info).
export const levelClasses: Record<
  StatusLevel,
  { text: string; bg: string; softBg: string; border: string; dot: string }
> = {
  ok: {
    text: 'text-ok',
    bg: 'bg-ok text-ok-foreground',
    softBg: 'bg-ok/15 text-ok',
    border: 'border-ok/40',
    dot: 'bg-ok',
  },
  warn: {
    text: 'text-warn',
    bg: 'bg-warn text-warn-foreground',
    softBg: 'bg-warn/15 text-warn',
    border: 'border-warn/40',
    dot: 'bg-warn',
  },
  err: {
    text: 'text-err',
    bg: 'bg-err text-err-foreground',
    softBg: 'bg-err/15 text-err',
    border: 'border-err/40',
    dot: 'bg-err',
  },
  info: {
    text: 'text-info',
    bg: 'bg-info text-info-foreground',
    softBg: 'bg-info/15 text-info',
    border: 'border-info/40',
    dot: 'bg-info',
  },
  idle: {
    text: 'text-muted-foreground',
    bg: 'bg-muted text-muted-foreground',
    softBg: 'bg-muted/60 text-muted-foreground',
    border: 'border-border',
    dot: 'bg-muted-foreground',
  },
}

/** Nível a partir de uma métrica 0-100 (quanto maior, mais crítico). */
export function levelFromUsage(value: number): StatusLevel {
  if (value >= 85) return 'err'
  if (value >= 65) return 'warn'
  return 'ok'
}

/** Nível a partir da temperatura em °C. */
export function levelFromTemp(celsius: number): StatusLevel {
  if (celsius >= 75) return 'err'
  if (celsius >= 60) return 'warn'
  return 'ok'
}

/** Nível a partir da intensidade de sinal 0-100. */
export function levelFromSignal(signal: number): StatusLevel {
  if (signal >= 60) return 'ok'
  if (signal >= 30) return 'warn'
  return 'err'
}
