import * as Menu from "@radix-ui/react-menubar";
import { PendingBadge } from "./header-notices";
import { Cpu, Play, Plug, Square, Unplug, LoaderCircle, Settings, Activity, Send, FolderOpen } from "lucide-react";

export type DeviceMenuProps = {
  connected: boolean;
  connecting: boolean;
  executing: boolean;
  canExecute: boolean;
  onConnect: () => void;
  reconnecting: boolean;
  onExecute: () => void;
  onStop: () => void;
  onSettings: () => void;
  onInfo: () => void;
  onManageFiles: () => void;
  hasInputs: boolean;
  onInputs: () => void;
  onShowLog: () => void;
  onDisconnect: () => void;
  onChooseDevice: () => void;
  onCancelReconnect: () => void;
  connectionIssue?: string;
  executionIssue?: string;
  executeDisabledReason?: string;
};

export function DeviceMenu(props: DeviceMenuProps) {
  return (
    <Menu.Menu>
      <Menu.Trigger className="spw-menu-trigger">
        <Cpu aria-hidden="true" />
        Dispositivo
        <PendingBadge messages={[props.connectionIssue]} />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
          {props.connected ? <>
            <Menu.Item className="spw-menu-item" onSelect={props.onDisconnect}><Unplug aria-hidden="true" />Desconectar</Menu.Item>
            <Menu.Item className="spw-menu-item" onSelect={props.onChooseDevice}><Plug aria-hidden="true" />Escolher outro dispositivo</Menu.Item>
          </> : <>
            <Menu.Item className="spw-menu-item" disabled={props.connecting || props.reconnecting} onSelect={props.onConnect} title={props.connectionIssue}>
              {props.connecting || props.reconnecting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Plug aria-hidden="true" />}
              {props.reconnecting ? "Reconectando" : props.connecting ? "Conectando" : "Conectar"}
              <PendingBadge messages={[props.connectionIssue]} />
            </Menu.Item>
            {props.reconnecting && <Menu.Item className="spw-menu-item" onSelect={props.onCancelReconnect}><Unplug aria-hidden="true" />Cancelar reconexão</Menu.Item>}
          </>}
          <Menu.Separator className="spw-menu-separator" />
          <Menu.Item className="spw-menu-item" disabled={!props.canExecute || props.executing} title={props.executeDisabledReason} onSelect={props.onExecute}>
            <Play aria-hidden="true" /> Executar
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.executing} onSelect={props.onStop}>
            <Square aria-hidden="true" /> Parar execução
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.connected || !props.hasInputs || !props.executing} onSelect={props.onInputs}>
            <Send aria-hidden="true" /> Entradas do programa
          </Menu.Item>
          <Menu.Separator className="spw-menu-separator" />
          <Menu.Item className="spw-menu-item" disabled={!props.connected} onSelect={props.onManageFiles}>
            <FolderOpen aria-hidden="true" /> Arquivos do dispositivo
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.connected} onSelect={props.onInfo}>
            <Activity aria-hidden="true" /> Diagnóstico do dispositivo
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.connected} onSelect={props.onSettings}>
            <Settings aria-hidden="true" /> Configurações do dispositivo
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Menu>
  );
}
