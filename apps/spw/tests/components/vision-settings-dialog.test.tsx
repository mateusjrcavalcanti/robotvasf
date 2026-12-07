// @vitest-environment jsdom
import {act} from "react";
import {createRoot} from "react-dom/client";
import {expect,it,vi} from "vitest";
import {VisionSettingsDialog} from "../../src/components/project-settings-dialog";
import {visionModeChangeReason} from "../../src/lib/vision";
it("bloqueia modos incompatíveis e identifica o bloco no hover",async()=>{
  const workspace={blocks:{blocks:[{type:"vision_object_sees"}]}};
  expect(visionModeChangeReason(workspace,"objects")).toBeUndefined();
  expect(visionModeChangeReason(workspace,"poses")).toMatch(/requer.*[Oo]bjet/);
  Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true});
  const host=document.createElement("div");document.body.append(host);const root=createRoot(host);const apply=vi.fn();
  try{
    await act(async()=>root.render(<VisionSettingsDialog mode="objects" workspace={workspace} suggested={null} onApply={apply} onClose={vi.fn()}/>));
    const label=[...document.querySelectorAll("label")].find(label=>label.textContent?.includes("Poses"))!;
    const input=label.querySelector("input")!;
    expect(input.disabled).toBe(true);expect(label.title).toContain("requer");
    await act(async()=>input.click());
    expect(document.querySelector<HTMLInputElement>('input[type="radio"]:checked')?.closest("label")?.textContent).toContain("Objetos");
  }finally{await act(async()=>root.unmount());host.remove();}
});
