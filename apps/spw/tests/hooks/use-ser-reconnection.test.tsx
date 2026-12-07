// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useSerReconnection } from "../../src/hooks/use-ser-reconnection";

let policy: ReturnType<typeof useSerReconnection>;
let root: ReturnType<typeof createRoot>;
let host: HTMLDivElement;
const target = {id:"previous-ser", name:"RobotVASF - SER"};
const attempt = vi.fn<(device: typeof target) => Promise<boolean>>();
const exhausted = vi.fn();
function Harness() { policy = useSerReconnection({attempt, onExhausted:exhausted}); return null; }
beforeEach(async () => {
  sessionStorage.clear();
  vi.useFakeTimers(); attempt.mockReset().mockResolvedValue(false); exhausted.mockReset();
  Object.assign(globalThis, {IS_REACT_ACT_ENVIRONMENT:true});
  host = document.createElement("div"); document.body.append(host); root = createRoot(host);
  await act(async () => root.render(<Harness />));
});
afterEach(async () => { await act(async () => root.unmount()); host.remove(); vi.useRealTimers(); });

it("não conecta por histórico ou por simplesmente abrir a página", async () => {
  await act(async () => { policy.lost(); await vi.advanceTimersByTimeAsync(60000); });
  expect(attempt).not.toHaveBeenCalled(); expect(policy.reconnecting).toBe(false);
});
it("recupera somente uma sessão estabelecida que caiu involuntariamente", async () => {
  attempt.mockResolvedValueOnce(true);
  await act(async () => { policy.connected(target); policy.lost(); });
  expect(policy.reconnecting).toBe(true);
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  expect(attempt).toHaveBeenCalledExactlyOnceWith(target);
  expect(policy.reconnecting).toBe(false);
  await act(async () => vi.advanceTimersByTimeAsync(60000));
  expect(attempt).toHaveBeenCalledOnce();
});
it("desconectar explicitamente cancela a recuperação e ignora o evento de desconexão", async () => {
  await act(async () => { policy.connected(target); policy.lost(); policy.stop(); policy.lost(); });
  await act(async () => vi.advanceTimersByTimeAsync(60000));
  expect(attempt).not.toHaveBeenCalled(); expect(policy.reconnecting).toBe(false);
});
it("não agenda outra tentativa após cancelar uma recuperação em andamento", async () => {
  let finish!: (success:boolean) => void;
  attempt.mockImplementationOnce(() => new Promise(resolve => {finish=resolve;}));
  await act(async () => {policy.connected(target); policy.lost();});
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  await act(async () => {policy.stop(); finish(false);});
  await act(async () => vi.advanceTimersByTimeAsync(60000));
  expect(attempt).toHaveBeenCalledOnce(); expect(exhausted).not.toHaveBeenCalled();
  expect(policy.reconnecting).toBe(false);
});
it("limita as tentativas e devolve o controle ao usuário após falhas", async () => {
  await act(async () => { policy.connected(target); policy.lost(); });
  await act(async () => vi.advanceTimersByTimeAsync(11000));
  expect(attempt).toHaveBeenCalledTimes(3); expect(exhausted).toHaveBeenCalledOnce();
  expect(policy.reconnecting).toBe(false);
});

it("retoma a sessão da mesma aba após descarregar e recarregar a página", async () => {
  await act(async () => {policy.connected(target); policy.suspend();});
  await act(async () => root.unmount());
  root = createRoot(host);
  attempt.mockResolvedValueOnce(true);
  await act(async () => root.render(<Harness />));
  expect(policy.reconnecting).toBe(true);
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  expect(attempt).toHaveBeenCalledExactlyOnceWith(target);
  expect(policy.reconnecting).toBe(false);
});
it("desconectar explicitamente impede a retomada também depois de recarregar", async () => {
  await act(async () => {policy.connected(target); policy.stop(); policy.suspend();});
  await act(async () => root.unmount());
  root = createRoot(host);
  await act(async () => root.render(<Harness />));
  await act(async () => vi.advanceTimersByTimeAsync(60000));
  expect(attempt).not.toHaveBeenCalled();
  expect(policy.reconnecting).toBe(false);
});
it("a limpeza do StrictMode não apaga a intenção de retomar a conexão", async () => {
  await act(async () => policy.connected(target));
  await act(async () => root.unmount()); root = createRoot(host);
  const {StrictMode} = await import("react");
  attempt.mockResolvedValueOnce(true);
  await act(async () => root.render(<StrictMode><Harness /></StrictMode>));
  await act(async () => vi.advanceTimersByTimeAsync(1000));
  expect(attempt).toHaveBeenCalledExactlyOnceWith(target);
});
