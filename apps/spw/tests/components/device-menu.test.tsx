// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import * as Menu from "@radix-ui/react-menubar";
import { expect, it, vi } from "vitest";
import { DeviceMenu, type DeviceMenuProps } from "../../src/components/device-menu";

it.each([false,true])("oferece as ações diretas sem modal (conectado=%s)",async connected=>{
  Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true});
  const host=document.createElement("div");document.body.append(host);const root=createRoot(host);
  const connect=vi.fn(),disconnect=vi.fn(),choose=vi.fn(),noop=vi.fn();
  const props:DeviceMenuProps={connected,connecting:false,reconnecting:false,executing:false,canExecute:false,hasInputs:false,
    onConnect:connect,onDisconnect:disconnect,onChooseDevice:choose,onCancelReconnect:noop,
    onExecute:noop,onStop:noop,onSettings:noop,onInfo:noop,onManageFiles:noop,onInputs:noop,onShowLog:noop};
  try {
    await act(async()=>root.render(<Menu.Root><DeviceMenu {...props}/></Menu.Root>));
    await act(async()=>host.querySelector('[role="menuitem"]')!.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true})));
    const items=[...document.querySelectorAll<HTMLElement>('[role="menu"] [role="menuitem"]')];
    expect(items.some(item=>item.textContent?.includes("Status da conexão"))).toBe(false);
    if(connected){
      expect(items.some(item=>item.textContent?.trim()==="Conectar")).toBe(false);
      await act(async()=>items.find(item=>item.textContent?.trim()==="Escolher outro dispositivo")!.click());
      expect(choose).toHaveBeenCalledOnce();
    }else{
      expect(items.some(item=>item.textContent?.trim()==="Desconectar")).toBe(false);
      await act(async()=>items.find(item=>item.textContent?.trim()==="Conectar")!.click());
      expect(connect).toHaveBeenCalledOnce();
    }
  }finally{await act(async()=>root.unmount());host.remove();}
});
