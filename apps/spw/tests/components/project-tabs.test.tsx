// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { ProjectTabs } from "../../src/components/project-tabs";
import { newDocument } from "../../src/lib/project";
it("salva a aba inativa pelo ícone de alterações usando o documento correto", async () => {
  Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
  const first = { ...newDocument(), name: "Primeiro" }, second = { ...newDocument(), name: "Segundo" };
  const onSave = vi.fn();
  const host = document.createElement("div"); document.body.append(host); const root = createRoot(host);
  try {
    await act(async () => root.render(<ProjectTabs documents={[first, second]} selectedId={first.id} disabled={false}
      onSelect={vi.fn()} onNew={vi.fn()} onClose={vi.fn()} onRename={vi.fn()} onSave={onSave} />));
    const save = host.querySelector<HTMLButtonElement>('button[aria-label="Salvar alterações de Segundo"]')!;
    expect(save).not.toBeNull();
    await act(async () => save.click()); expect(onSave).toHaveBeenCalledWith(second.id);
  } finally { await act(async () => root.unmount()); host.remove(); }
});
