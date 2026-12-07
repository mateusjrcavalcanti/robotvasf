// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { AppMenu } from "../../src/components/app-menu";
it("routes pending indicators to the project menu and affected item without ellipses", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const host = document.createElement("div"); document.body.append(host); const root = createRoot(host);
  const noop = vi.fn();
  try {
    await act(async () => root.render(<AppMenu disabled={false} theme="dark" pending={{modules:["Associe o sensor ambiental"]}}
      onNew={noop} onOpen={noop} onSave={noop} onSaveElsewhere={noop} onMapModules={noop} onShowCode={noop} onHelp={noop} onToggleTheme={noop} onVision={noop} onStorage={noop}
      device={{ connected:false, connecting:false, executing:false, canExecute:false, hasInputs:false,
        onConnect:noop, reconnecting:false, onExecute:noop, onStop:noop, onSettings:noop,
        onInfo:noop, onManageFiles:noop, onInputs:noop, onShowLog:noop, onDisconnect:noop, onChooseDevice:noop, onCancelReconnect:noop }} />));
    const project = [...host.querySelectorAll('[role="menuitem"]')].find(item => item.textContent?.startsWith("Projeto"))!;
    expect(project.textContent).toContain("Com pendências");
    await act(async () => project.dispatchEvent(new KeyboardEvent("keydown", { key:"ArrowDown", bubbles:true })));
    const menu = document.querySelector('[role="menu"]')!;
    expect(menu).not.toBeNull();
    expect(menu.textContent).not.toMatch(/…|\.{3}/);
    const modules = [...menu.querySelectorAll('[role="menuitem"]')].find(item => item.textContent?.includes("Módulos do projeto"))!;
    expect(modules.textContent).toContain("Com pendências");
    const save = [...menu.querySelectorAll('[role="menuitem"]')].find(item => item.textContent === "Salvar")!;
    expect(save.textContent).not.toContain("Com pendências");
  } finally { await act(async () => root.unmount()); host.remove(); }
});
