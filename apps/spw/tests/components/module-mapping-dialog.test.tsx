// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { moduleIconUrl } from "../../src/components/blockly/module-icons";
import { ModuleMappingDialog } from "../../src/components/module-mapping-dialog";

it("updates inventory arriving after opening and keeps the interface independent of sensor sides", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  const resource = { id: "environment", name: "Clima", kind: "ambiental" as const };
  const apply = vi.fn();
  const props = { workspace: {}, resources: [resource], bindings: {}, modules: [], connected: true, running: false, onClose: vi.fn(), onApply: apply };
  try {
    await act(async () => root.render(<ModuleMappingDialog {...props} />));
    expect(document.body.textContent).toContain("Nenhum módulo foi detectado");
    await act(async () => root.render(<ModuleMappingDialog {...props} modules={[{ address: 3, name: "Ambiental", capabilities: ["ambiental"] }]} />));
    const select = document.querySelector('select[aria-label="Associação de Clima"]') as HTMLSelectElement;
    expect([...select.options].map(option => option.textContent)).toContain("Ambiental · endereço 3");
    expect(select.value).toBe("3:0");
    expect(document.body.textContent).not.toMatch(/inverter|esquerda\/direita|dois IR/i);
    await act(async () => { [...document.querySelectorAll("button")].find(button => button.textContent === "Aplicar módulos")!.click(); });
    expect(apply).toHaveBeenCalledWith([resource], { environment: { address: 3, channel: 0 } });
  } finally { await act(async () => root.unmount()); container.remove(); }
});

it("manages modules visually offline and reveals associations on connection without replacing the draft", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const container = document.createElement("div"); document.body.append(container);
  const root = createRoot(container);
  const apply = vi.fn();
  const props = { workspace: {}, resources: [], bindings: {}, modules: [], connected: false, running: false, onClose: vi.fn(), onApply: apply };
  try {
    await act(async () => root.render(<ModuleMappingDialog {...props} />));
    expect(document.body.textContent).toContain("Módulos do projeto");
    expect(document.querySelector('select[aria-label^="Associação"]')).toBeNull();
    const add = document.querySelector('button[aria-label="Adicionar Ambiental"]') as HTMLButtonElement;
    expect(add.querySelector("img")?.getAttribute("src")).toBe(moduleIconUrl(["ambiental"]));
    await act(async () => add.click());
    expect(document.querySelector('input[aria-label="Nome de Ambiental 1"]')).not.toBeNull();
    expect(document.querySelector('select[aria-label^="Associação"]')).toBeNull();
    await act(async () => root.render(<ModuleMappingDialog {...props} connected modules={[{ address: 3, name: "Ambiental", capabilities: ["ambiental"] }]} />));
    expect(document.body.textContent).toContain("Módulos do projeto");
    const select = document.querySelector('select[aria-label="Associação de Ambiental 1"]') as HTMLSelectElement;
    expect(select.value).toBe("3:0");
    await act(async () => root.render(<ModuleMappingDialog {...props} />));
    expect(document.querySelector('select[aria-label^="Associação"]')).toBeNull();
    await act(async () => { [...document.querySelectorAll("button")].find(button => button.textContent === "Aplicar módulos")!.click(); });
    expect(apply).toHaveBeenCalledWith([expect.objectContaining({ name: "Ambiental 1", kind: "ambiental" })], expect.any(Object));
  } finally { await act(async () => root.unmount()); container.remove(); }
});
