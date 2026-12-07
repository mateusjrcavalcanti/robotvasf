// @vitest-environment jsdom
import * as Blockly from "blockly";
import { expect,it,vi } from "vitest";
vi.mock("blockly",async(importOriginal)=>{const actual=await importOriginal<typeof import("blockly")>();return {...actual,svgResize:vi.fn()};});
import {addPlayControl,setPlayControlState} from "../../../src/components/blockly/play-control";

it("aligns the control to the left of both zoom buttons and toggles play/stop accessibly",()=>{
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"); document.body.append(svg);
  const zoom=Object.create(Blockly.ZoomControls.prototype);
  zoom.getBoundingRectangle=()=>new Blockly.utils.Rect(200,309,500,532);
  let positionable:Blockly.IPositionable|undefined;
  const manager={getComponents:()=>[zoom],addComponent:({component}:{component:Blockly.IPositionable})=>{positionable=component;},removeComponent:vi.fn()};
  const workspace={getParentSvg:()=>svg,getComponentManager:()=>manager} as unknown as Blockly.WorkspaceSvg;

  const action=vi.fn(); const dispose=addPlayControl(workspace,action);
  try {
    positionable!.position({} as Parameters<Blockly.IPositionable["position"]>[0],[]);
    const control=svg.querySelector(".blocklyPlayControl")!;
    expect(control.getAttribute("transform")).toBe("translate(422, 243)");
    expect(positionable!.getBoundingRectangle()!.getHeight()).toBe(66);
    expect(positionable!.getBoundingRectangle()!.getWidth()).toBe(66);
    expect(control.querySelector("circle")!.getAttribute("r")).toBe("32");
    setPlayControlState(control,false,false);
    expect(control.getAttribute("aria-label")).toBe("Executar");
    expect(control.classList.contains("is-running")).toBe(false);
    control.dispatchEvent(new MouseEvent("click",{bubbles:true})); expect(action).toHaveBeenCalledTimes(1);
    setPlayControlState(control,true,false);
    expect(control.classList.contains("is-running")).toBe(true);
    expect(control.getAttribute("aria-label")).toBe("Parar execução");
    expect(control.querySelector("path")!.getAttribute("d")).toBe("M24 24h18v18H24z");
    control.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true})); expect(action).toHaveBeenCalledTimes(2);
    setPlayControlState(control,false,true,"Conecte ao SER");
    control.dispatchEvent(new MouseEvent("click",{bubbles:true})); expect(action).toHaveBeenCalledTimes(2);
    expect(control.getAttribute("aria-label")).toBe("Conecte ao SER");
    expect(control.getAttribute("tabindex")).toBe("0");
    control.dispatchEvent(new MouseEvent("mouseenter"));
    expect(document.querySelector('[role="tooltip"]')?.textContent).toBe("Conecte ao SER");
    setPlayControlState(control,false,true,"Associe os módulos do projeto");
    expect(document.querySelector('[role="tooltip"]')?.textContent).toBe("Associe os módulos do projeto");
    control.dispatchEvent(new MouseEvent("mouseleave"));
    expect(document.querySelector('[role="tooltip"]')).toBeNull();
  } finally {dispose();svg.remove();}
});
