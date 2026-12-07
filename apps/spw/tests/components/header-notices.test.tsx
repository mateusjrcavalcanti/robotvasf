// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it } from "vitest";
import { PendingBadge, PendingMessages, pendingNotice } from "../../src/components/header-notices";
it("keeps success messages out of warnings and shows actionable details in context", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  expect(pendingNotice("Projeto salvo neste navegador.")).toBeUndefined();
  expect(pendingNotice("Dispositivo conectado")).toBeUndefined();
  const host = document.createElement("div"); document.body.append(host); const root = createRoot(host);
  try {
    await act(async () => root.render(<PendingBadge messages={[]} />)); expect(host.textContent).toBe("");
    await act(async () => root.render(<><PendingBadge messages={["Associe o sensor"]} /><PendingMessages messages={["Associe o sensor", "Associe o sensor"]} /></>));
    expect(host.textContent).toContain("Com pendências");
    expect(host.querySelector('section[aria-label="Pendências para resolver"]')).not.toBeNull();
    expect(host.querySelectorAll("li")).toHaveLength(1);
    expect(host.querySelector('button[aria-label="Ver notificações"]')).toBeNull();
  } finally { await act(async () => root.unmount()); host.remove(); }
});
