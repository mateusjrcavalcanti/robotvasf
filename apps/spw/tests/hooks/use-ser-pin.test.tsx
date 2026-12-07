// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useSerPin } from "../../src/hooks/use-ser-pin";
import { SerPinDialog } from "../../src/components/ser-pin-dialog";

let controller: ReturnType<typeof useSerPin>;
let root: ReturnType<typeof createRoot>;
let container: HTMLDivElement;
function Harness() {
  controller = useSerPin();
  return controller.open ? <SerPinDialog onConfirm={controller.finish} onCancel={() => controller.finish(null)} /> : null;
}
beforeEach(async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => root.render(<Harness />));
});
afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

it("mantém a solicitação e o modal abertos ao alternar de janela", async () => {
  const settled = vi.fn();
  act(() => { void controller.requestPin().then(settled); });
  await act(async () => {
    window.dispatchEvent(new Event("blur"));
    window.dispatchEvent(new Event("focus"));
  });
  expect(document.querySelector('[role="dialog"]')).not.toBeNull();
  expect(settled).not.toHaveBeenCalled();
  expect(document.querySelector('button[type="submit"]')?.hasAttribute("disabled")).toBe(true);
});

it("entrega o PIN com zeros iniciais sem abrir um popup nativo", async () => {
  let pending!: Promise<string | null>;
  act(() => { pending = controller.requestPin(); });
  act(() => controller.finish("012345"));
  await expect(pending).resolves.toBe("012345");
  expect(document.querySelector('[role="dialog"]')).toBeNull();
});

it("cancela a solicitação quando o usuário clica em Cancelar", async () => {
  let pending!: Promise<string | null>;
  act(() => { pending = controller.requestPin(); });
  const cancel = [...document.querySelectorAll("button")].find(button => button.textContent === "Cancelar");
  expect(cancel).toBeDefined();
  act(() => cancel!.click());
  await expect(pending).resolves.toBeNull();
  expect(document.querySelector('[role="dialog"]')).toBeNull();
});
