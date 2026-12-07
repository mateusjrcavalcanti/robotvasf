import * as Menu from "@radix-ui/react-menubar";
import { CircleHelp, Code2, Eye, FolderOpen, Info, Moon, Plus, Save, Sun, ScrollText, Boxes, Camera, HardDrive } from "lucide-react";
import { PendingBadge } from "./header-notices";
import { DeviceMenu, type DeviceMenuProps } from "./device-menu";

type AppMenuProps = {
  disabled: boolean;
  theme: "light" | "dark";
  device: DeviceMenuProps;
  onNew: () => void;
  onOpen: () => void;
  onSave: () => void;
  onSaveElsewhere: () => void;
  onMapModules: () => void;
  onShowCode: () => void;
  onHelp: () => void;
  onToggleTheme: () => void;
  onVision: () => void;
  onStorage: () => void;
  pending: { modules: string[]; vision?: string; program?: string; storage?: string };
};
export function AppMenu({
  disabled: saving,
  theme,
  device,
  onNew: newProject,
  onOpen,
  onSave,
  onSaveElsewhere,
  onMapModules,
  onShowCode,
  onHelp,
  onToggleTheme,
  onVision, onStorage, pending,
}: AppMenuProps) {
  return (
    <Menu.Root className="flex items-center gap-1" aria-label="Menu principal">
      <Menu.Menu>
        <Menu.Trigger className="spw-menu-trigger">
          <FolderOpen aria-hidden="true" />
          Projeto
          <PendingBadge messages={[...pending.modules, pending.vision, pending.storage]} />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={newProject}>
              <Plus />
              Novo projeto
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onOpen}>
              <FolderOpen />
              Abrir projeto
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onSave}>
              <Save />
              Salvar
              <PendingBadge messages={[pending.storage]} />
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onSaveElsewhere}>
              <Save />
              Salvar em
            </Menu.Item>
            <Menu.Separator className="spw-menu-separator" />
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onMapModules}>
              <Boxes /> Módulos do projeto
              <PendingBadge messages={pending.modules} />
            </Menu.Item>
            <Menu.Item className="spw-menu-item" onSelect={onVision}>
              <Camera /> Visão do projeto
              <PendingBadge messages={[pending.vision]} />
            </Menu.Item>
            {pending.storage && <Menu.Item className="spw-menu-item" onSelect={onStorage}>
              <HardDrive /> Estado do salvamento
              <PendingBadge messages={[pending.storage]} />
            </Menu.Item>}
          </Menu.Content>
        </Menu.Portal>
      </Menu.Menu>
      <Menu.Menu>
        <Menu.Trigger className="spw-menu-trigger">
          <Eye aria-hidden="true" />
          Ver
          <PendingBadge messages={[pending.program, device.executionIssue]} />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
            <Menu.Item className="spw-menu-item" onSelect={onShowCode}>
              <Code2 />
              Código Python
              <PendingBadge messages={[pending.program]} />
            </Menu.Item>
            <Menu.Item className="spw-menu-item" onSelect={device.onShowLog}>
              <ScrollText /> Log de execução
              <PendingBadge messages={[device.executionIssue]} />
            </Menu.Item>
            <Menu.Separator className="spw-menu-separator" />
            <Menu.Item className="spw-menu-item" onSelect={onToggleTheme}>
              {theme === "light" ? <Moon /> : <Sun />}
              {theme === "light" ? "Tema escuro" : "Tema claro"}
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Menu>
      <DeviceMenu {...device} />
      <Menu.Menu>
        <Menu.Trigger className="spw-menu-trigger">
          <CircleHelp aria-hidden="true" />
          Ajuda
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
            <Menu.Item className="spw-menu-item" onSelect={onHelp}>
              <Info />
              Sobre o RobotVASF
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Menu>
    </Menu.Root>
  );
}
