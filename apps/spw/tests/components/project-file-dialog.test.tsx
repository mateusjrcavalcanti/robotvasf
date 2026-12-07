// @vitest-environment jsdom
import {act} from "react";
import {createRoot} from "react-dom/client";
import {expect,it,vi} from "vitest";
import {ProjectFileDialog} from "../../src/components/project-file-dialog";
import type {SerClient} from "../../src/lib/ser-client";
it("mostra os arquivos do SER ao abrir e filtra por tipo sem escondê-los em pastas",async()=>{
  Object.assign(globalThis,{IS_REACT_ACT_ENVIRONMENT:true});
  const command=vi.fn(async(type:string)=>type==="project.list"?{projects:[]}:{assets:[{name:"teste.wav",sha256:"a".repeat(64),size:1234,kind:"audio"}]});
  const host=document.createElement("div");document.body.append(host);const root=createRoot(host);const noop=vi.fn();
  try{
    await act(async()=>root.render(<ProjectFileDialog mode="manage" name="" projects={[]} busy={false} device={{command} as unknown as SerClient}
      onClose={noop} onOpen={noop} onSave={noop} onSaveDevice={noop} onDeviceAssetsChanged={noop} onRename={noop} onDuplicate={noop} onDelete={noop}/>));
    expect(document.body.textContent).toContain("teste.wav");
    expect(document.body.textContent).not.toContain("Nenhum arquivo salvo");
    const images=[...document.querySelectorAll("button")].find(button=>button.textContent?.startsWith("Imagens"))!;
    await act(async()=>images.click());expect(document.body.textContent).not.toContain("teste.wav");
    const all=[...document.querySelectorAll("button")].find(button=>button.textContent?.startsWith("Todos os arquivos"))!;
    await act(async()=>all.click());expect(document.body.textContent).toContain("teste.wav");
    expect(command).toHaveBeenCalledWith("asset.list",{});
  }finally{await act(async()=>root.unmount());host.remove();}
});
