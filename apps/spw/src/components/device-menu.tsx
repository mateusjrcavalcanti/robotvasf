import * as Menu from "@radix-ui/react-menubar";
import { Cpu, Play, Plug, Square, Unplug } from "lucide-react";

export type DeviceMenuProps = {
  connected: boolean;
  connecting: boolean;
  executing: boolean;
  canExecute: boolean;
  onConnect: () => void;
  onDisconnect: () => void;
  onExecute: () => void;
  onStop: () => void;
  onData: () => void;
};

export function DeviceMenu(props: DeviceMenuProps) {
  return (
    <Menu.Menu>
      <Menu.Trigger className="spw-menu-trigger">
        <Cpu aria-hidden="true" />
        Dispositivo
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
          {props.connected ? (
            <Menu.Item className="spw-menu-item" onSelect={props.onDisconnect}>
              <Unplug aria-hidden="true" /> Desconectar
            </Menu.Item>
          ) : (
            <Menu.Item className="spw-menu-item" disabled={props.connecting} onSelect={props.onConnect}>
              <Plug aria-hidden="true" /> {props.connecting ? "Conectando…" : "Conectar"}
            </Menu.Item>
          )}
          <Menu.Item className="spw-menu-item" disabled={!props.canExecute} onSelect={props.onExecute}>
            <Play aria-hidden="true" /> {props.executing ? "Executando…" : "Executar"}
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.connected} onSelect={props.onData}>
            <Cpu aria-hidden="true" /> Dados da execução
          </Menu.Item>
          <Menu.Item className="spw-menu-item" disabled={!props.executing} onSelect={props.onStop}>
            <Square aria-hidden="true" /> Parar execução
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Menu>
  );
}
