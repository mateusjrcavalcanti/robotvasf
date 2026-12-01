import * as Menu from "@radix-ui/react-menubar";
import { CircleHelp, Code2, Eye, FolderOpen, Info, Moon, Plus, Save, Sun } from "lucide-react";
import { DeviceMenu, type DeviceMenuProps } from "./device-menu";

type AppMenuProps = {
  disabled: boolean;
  theme: "light" | "dark";
  device: DeviceMenuProps;
  onNew: () => void;
  onOpen: () => void;
  onSave: () => void;
  onMedia?: () => void;
  onShowCode: () => void;
  onHelp: () => void;
  onToggleTheme: () => void;
};
export function AppMenu({
  disabled: saving,
  theme,
  device,
  onNew: newProject,
  onOpen,
  onSave,
  onMedia,
  onShowCode,
  onHelp,
  onToggleTheme,
}: AppMenuProps) {
  return (
    <Menu.Root className="flex items-center gap-1" aria-label="Menu principal">
      <Menu.Menu>
        <Menu.Trigger className="spw-menu-trigger">
          <FolderOpen aria-hidden="true" />
          Arquivo
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={newProject}>
              <Plus />
              Novo
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onOpen}>
              <FolderOpen />
              Abrir
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onSave}>
              <Save />
              Salvar
            </Menu.Item>
            <Menu.Item className="spw-menu-item" disabled={saving} onSelect={onMedia}>
              <FolderOpen />Arquivos do programa
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Menu>
      <Menu.Menu>
        <Menu.Trigger className="spw-menu-trigger">
          <Eye aria-hidden="true" />
          Exibir
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="start" sideOffset={5} className="spw-menu-panel">
            <Menu.Item className="spw-menu-item" onSelect={onShowCode}>
              <Code2 />
              Código
            </Menu.Item>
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
