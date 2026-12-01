'use client'

import { useState } from 'react'
import { Bluetooth, Radio, Search, Square } from 'lucide-react'

import type { BluetoothDevice } from '../../lib/kiosk/types'

import { DeviceListItem } from './cards'
import { ScreenHeader, StatusPill } from './ui'
import { PageControls, usePagedItems } from './pagination'

// ---------------------------------------------------------------------------
// BluetoothScreen — adaptador, BLE, lista de dispositivos e pareamento.
// ---------------------------------------------------------------------------
export function BluetoothScreen({
  devices,
  adapterOn,
  bleActive,
  agentActive,
  discovering,
  onBack,
  onStartPairing,
  onStopPairing,
  onConnect,
  onDisconnect,
}: {
  devices: BluetoothDevice[]
  adapterOn: boolean
  bleActive: boolean
  agentActive: boolean
  discovering: boolean
  onBack: () => void
  onStartPairing: () => void
  onStopPairing: () => void
  onConnect: (id: string) => void
  onDisconnect: (id: string) => void
}) {
  const [category, setCategory] = useState<'paired' | 'available'>('available')
  const paired = devices.filter((d) => d.paired)
  const available = devices.filter((d) => !d.paired)

  const paging = usePagedItems(category === 'paired' ? paired : available, 4)

  return (
    <div className="flex h-full flex-col">
      <ScreenHeader title="Bluetooth" subtitle={`${devices.length} dispositivos`} icon={Bluetooth} onBack={onBack} />

      <div className="grid min-h-0 flex-1 grid-cols-4 gap-2 p-2">
        {/* Coluna de controle: adaptador, BLE e pareamento */}
        <div className="col-span-1 flex flex-col gap-2">
          <div className="flex items-center gap-2.5 rounded-2xl border border-border bg-card p-2">
            <div className={`flex size-10 items-center justify-center rounded-xl ${adapterOn ? 'bg-ok/15' : 'bg-muted/60'}`}>
              <Bluetooth className={`size-5 ${adapterOn ? 'text-ok' : 'text-muted-foreground'}`} aria-hidden />
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Adaptador</div>
              <div className="text-sm font-semibold">{adapterOn ? 'Ligado' : 'Desligado'}</div>
            </div>
          </div>
          <div className="flex items-center gap-2.5 rounded-2xl border border-border bg-card p-2">
            <div className={`flex size-10 items-center justify-center rounded-xl ${bleActive ? 'bg-info/15' : 'bg-muted/60'}`}>
              <Radio className={`size-5 ${bleActive ? 'text-info' : 'text-muted-foreground'}`} aria-hidden />
            </div>
            <div>
              <div className="text-xs text-muted-foreground">BLE</div>
              <div className="text-sm font-semibold">{bleActive ? 'Ativo' : 'Inativo'}</div>
            </div>
          </div>
          <div className="flex items-center gap-2.5 rounded-2xl border border-border bg-card p-2">
            <div className={`flex size-10 items-center justify-center rounded-xl ${agentActive ? 'bg-ok/15' : 'bg-muted/60'}`}>
              <Search className={`size-5 ${agentActive ? 'text-ok' : 'text-muted-foreground'}`} aria-hidden />
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Agente</div>
              <div className="text-sm font-semibold">{agentActive ? 'Ativo' : 'Inativo'}</div>
            </div>
          </div>
          {discovering ? (
            <button
              type="button"
              onClick={onStopPairing}
              className="mt-auto flex items-center justify-center gap-2 rounded-xl bg-err/15 py-3 font-medium text-err transition active:scale-95"
            >
              <Square className="size-4" aria-hidden />
              Parar busca
            </button>
          ) : (
            <button
              type="button"
              onClick={onStartPairing}
              className="mt-auto flex items-center justify-center gap-2 rounded-xl bg-primary py-3 font-medium text-primary-foreground transition active:scale-95"
            >
              <Search className="size-4" aria-hidden />
              Parear dispositivo
            </button>
          )}
        </div>

        <div className="col-span-3 flex min-h-0 flex-col gap-3">
          <div role="tablist" aria-label="Dispositivos Bluetooth" className="grid grid-cols-2 gap-2">
            {(['paired', 'available'] as const).map(value => <button key={value} role="tab" type="button" aria-selected={category === value}
              onClick={() => { setCategory(value); paging.setPage(0); }}
              className={"h-10 rounded-xl border text-xs font-medium " + (category === value ? "border-primary bg-primary/15 text-primary" : "border-border bg-card")}>
              {value === 'paired' ? 'Pareados' : 'Disponíveis'} · {value === 'paired' ? paired.length : available.length}
            </button>)}
          </div>
          {discovering && <StatusPill level="info" label="Buscando..." className="self-start" />}
          <div className="grid grid-cols-2 gap-2">
            {paging.items.map(device => <DeviceListItem key={device.id} device={device} onConnect={onConnect} onDisconnect={onDisconnect} />)}
          </div>
          {!paging.items.length && <p className="my-auto text-center text-xs text-muted-foreground">Nenhum dispositivo {category === 'paired' ? 'pareado' : 'encontrado'}.</p>}
          <div className="mt-auto"><PageControls {...paging} label="Dispositivos Bluetooth" /></div>
        </div>
      </div>
    </div>
  )
}
