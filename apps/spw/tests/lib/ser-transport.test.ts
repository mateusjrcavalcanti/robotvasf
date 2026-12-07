import { describe, expect, it, vi } from "vitest";
import { serTransport } from "../../src/lib/ser-transport";
import { SerClient } from "../../src/lib/ser-client";

describe("conexão padronizada do SER", () => {
  it("refaz a conexão GATT após erro transitório na autorização", async () => {
    const events = Object.assign(new EventTarget(), { startNotifications: vi.fn().mockResolvedValue(undefined) });
    const command = Object.assign(new EventTarget(), { writeValueWithResponse: vi.fn().mockResolvedValue(undefined) });
    const service = { getCharacteristic: vi.fn(async (uuid: string) => uuid.includes("0003-") ? events : command) };
    const device = Object.assign(new EventTarget(), {
      name: "RobotVASF SER",
      gatt: { connected: true, connect: vi.fn().mockResolvedValue({ getPrimaryService: vi.fn().mockResolvedValue(service) }), disconnect: vi.fn() },
    });
    const requestDevice = vi.fn().mockResolvedValue(device);
    vi.stubGlobal("navigator", { bluetooth: { requestDevice } });
    try {
      const client = new SerClient();
      let helloCount = 0;
      vi.spyOn(client, "command").mockImplementation(async type => {
        if (type === "hello") {
          if (++helloCount === 1) throw new Error("GATT Error Unknown");
          return { type: "hello_ack", requires_authorization: false, protocol_version: 1,
            limits: { frame_bytes: 20, message_bytes: 16384 } };
        }
        if (type === "modules.list") return { type: "modules", modules: [] };
        if (type === "device.info") return { type: "device.info", settings: { name: "SER", hostname: "ser", volume: 50 }, metrics: { cpu: 1, memory: 2, temperature: 30, uptime_seconds: 1 } };
        return { type: "execution.status", execution: { id: null, status: "idle" } };
      });
      await expect(client.connectBluetooth()).resolves.toMatchObject({ type: "hello_ack" });
      expect(device.gatt.connect).toHaveBeenCalledTimes(2);
      expect(requestDevice).toHaveBeenCalledOnce();
      client.disconnect();
    } finally { vi.unstubAllGlobals(); }
  });

  it("ignora fragmentos atrasados da conexão anterior ao receber uma nova resposta", () => {
    const client = new SerClient();
    const receive = (client as unknown as { receive(frame: number[]): void }).receive.bind(client);
    const bytes = new TextEncoder().encode(JSON.stringify({ version: 1, type: "modules", modules: [], reply_to: null }));
    const count = Math.ceil(bytes.length / 13);
    const frame = (transfer: number, index: number) => [
      1, 0, transfer, 0, index, 0, count, ...bytes.slice(index * 13, (index + 1) * 13),
    ];
    const modules = vi.fn();
    client.onModules = modules;
    expect(() => receive(frame(9, 1))).not.toThrow();
    receive(frame(8, 0));
    expect(() => receive(frame(9, 1))).not.toThrow();
    for (let index = 0; index < count; index++) receive(frame(10, index));
    expect(modules).toHaveBeenCalledWith([]);
  });

  it("usa simulação no desenvolvimento e BLE em produção", () => {
    expect(serTransport("", true)).toBe("simulation");
    expect(serTransport("", false)).toBe("ble");
  });

  it("permite testar BLE no desenvolvimento e simulação no build", () => {
    expect(serTransport("ble", true)).toBe("ble");
    expect(serTransport("simulation", false)).toBe("simulation");
    expect(() => serTransport("invalid", false)).toThrow("VITE_SER_TRANSPORT");
  });

  it("encaminha Conectar ao adaptador BLE quando configurado", async () => {
    const client = new SerClient();
    const connect = vi.spyOn(client, "connectBluetooth").mockResolvedValue({ type: "authorized" });
    await expect(client.connect("ble")).resolves.toEqual({ type: "authorized" });
    expect(connect).toHaveBeenCalledOnce();
  });
});


it.each(["conexão GATT", "descoberta do serviço SER"])("identifica falha na etapa %s", async stage => {
  const failure = new Error("Connection attempt failed.");
  const device = Object.assign(new EventTarget(), {
    name: "RobotVASF SER",
    gatt: {
      connected: false,
      connect: stage === "conexão GATT" ? vi.fn().mockRejectedValue(failure) : vi.fn().mockResolvedValue({
        getPrimaryService: vi.fn().mockRejectedValue(failure),
      }),
      disconnect: vi.fn(),
    },
  });
  const requestDevice = vi.fn().mockResolvedValue(device);
  vi.stubGlobal("navigator", { bluetooth: { requestDevice } });
  try {
    const client = new SerClient();
    await expect(client.connectBluetooth()).rejects.toThrow(`Falha BLE em ${stage} (RobotVASF SER): Connection attempt failed.`);
    expect(device.gatt.disconnect).toHaveBeenCalledTimes(2);
    expect(requestDevice).toHaveBeenCalledWith({
      filters: [{ namePrefix: "RobotVASF" }],
      optionalServices: ["9bb70001-6e5f-4d42-9235-764173460001"],
    });
  } finally { vi.unstubAllGlobals(); }
});

it.each([true, false])("reads inventory explicitly after connecting (PIN required: %s)", async requiresPin => {
  const client = new SerClient();
  const modules = [{ address: 8, name: "Infravermelho", capabilities: ["infravermelho"], infrared_channels: 1 }];
  client.requestPin = vi.fn().mockResolvedValue("1234");
  const command = vi.spyOn(client, "command").mockImplementation(async type => {
    if (type === "hello") return { type: "hello_ack", requires_authorization: requiresPin, protocol_version: 1, limits: { frame_bytes: 20, message_bytes: 16384 } };
    if (type === "authorize") return { type: "authorized", modules: [] };
    if (type === "modules.list") return { type: "modules", modules };
    if (type === "device.info") return { type: "device.info", modules, settings: { name: "SER", hostname: "ser", volume: 50 }, metrics: { cpu: 1, memory: 2, temperature: 30, uptime_seconds: 1 } };
    return { type: "execution.status", execution: { id: null, status: "idle" } };
  });
  const reply = await (client as unknown as { authorize(): Promise<{ modules: unknown }> }).authorize();
  expect(reply.modules).toEqual(modules);
  expect(command).toHaveBeenCalledWith("modules.list", {});
  expect(client.requestPin).toHaveBeenCalledTimes(requiresPin ? 1 : 0);
});

it.each([false, true])("uses the initial snapshot without redundant queries (PIN required: %s)", async requiresPin => {
  const client = new SerClient();
  client.requestPin = vi.fn().mockResolvedValue("1234");
  const snapshot = { initial_state: true, settings: { name: "SER", hostname: "ser", volume: 50 },
    metrics: { cpu: 10, memory: 30, temperature: 40, uptime_seconds: 60 }, modules: [], execution: { id: null, status: "idle" } };
  const command = vi.spyOn(client, "command").mockImplementation(async type => {
    if (type === "hello") return { type: "hello_ack", protocol_version: 1, requires_authorization: requiresPin,
      limits: { frame_bytes: 20, message_bytes: 16384 }, ...(requiresPin ? {} : snapshot) };
    if (type === "authorize") return { type: "authorized", ...snapshot };
    throw Error(`Unexpected redundant query: ${type}`);
  });
  await (client as unknown as { authorize(): Promise<unknown> }).authorize();
  expect(command).toHaveBeenCalledTimes(requiresPin ? 2 : 1);
  expect(client.state.getSnapshot().info?.settings.hostname).toBe("ser");
});

describe("prioridade e pacotes BLE negociados", () => {
  function packets(message: unknown, transfer: number, size = 20) {
    const data = new TextEncoder().encode(JSON.stringify({ version: 1, ...message as object }));
    const payload = size - 7, count = Math.ceil(data.length / payload);
    return Array.from({ length: count }, (_, index) => [1, transfer >> 8, transfer & 255, index >> 8, index & 255, count >> 8, count & 255, ...data.slice(index * payload, (index + 1) * payload)]);
  }

  it("recebe resposta entre fragmentos de telemetria sem perder nenhuma mensagem", () => {
    const client = new SerClient();
    const internal = client as unknown as { multiplex: boolean; receive(frame: number[]): void };
    internal.multiplex = true;
    client.state.accept({ type: "modules", modules: [{ address: 3, name: "Ambiente", capabilities: [] }] });
    const telemetry = packets({ type: "modules", modules: [{ address: 3, name: "Ambiente", capabilities: [] }] }, 1);
    const readings = packets({ type: "sensor.readings", readings: [{ address: 3, values: { temperature_c: 25 } }], timestamp: 1 }, 2, 244);
    internal.receive(telemetry[0]);
    readings.forEach(frame => internal.receive(frame));
    telemetry.slice(1).forEach(frame => internal.receive(frame));
    expect(client.state.getSnapshot().modules[0].name).toBe("Ambiente");
    expect(client.state.getSnapshot().readings[0].values?.temperature_c).toBe(25);
    client.disconnect();
  });

  it("usa o tamanho negociado e abre e fecha a janela em um upload", async () => {
    const client = new SerClient();
    const internal = client as unknown as {
      frameBytes: number; transferWindow: boolean;
      characteristic: { writeValueWithResponse(value: Uint8Array): Promise<void> };
      receive(frame: number[]): void;
    };
    internal.frameBytes = 244;
    internal.transferWindow = true;
    const messages: { type: string; payload: { active?: boolean } }[] = [];
    let body: number[] = [];
    const sizes: number[] = [];
    internal.characteristic = { async writeValueWithResponse(value) {
      sizes.push(value.length);
      const index = value[3] * 256 + value[4], count = value[5] * 256 + value[6];
      if (index === 0) body = [];
      body.push(...value.slice(7));
      if (index + 1 === count) {
        const message = JSON.parse(new TextDecoder().decode(new Uint8Array(body)));
        messages.push(message);
        packets({ type: "ok", reply_to: message.id }, message.id + 10).forEach(frame => internal.receive(frame));
      }
    } };
    await client.command("program.upload", { text: "x".repeat(4000) });
    expect(messages.map(item => item.type)).toEqual(["transport.window", "program.upload", "transport.window"]);
    expect(messages[0].payload.active).toBe(true);
    expect(messages[2].payload.active).toBe(false);
    expect(Math.max(...sizes)).toBe(244);
    expect(sizes.length).toBeLessThan(25);
    client.disconnect();
  });
});

describe("reconexão e sessão BLE abandonada", () => {
  function savedDevice() {
    const events = Object.assign(new EventTarget(), {
      startNotifications: vi.fn().mockResolvedValue(undefined), stopNotifications: vi.fn().mockResolvedValue(undefined),
    });
    return Object.assign(new EventTarget(), { name: "RobotVASF - ser", gatt: {
      connected: false, disconnect: vi.fn(), connect: vi.fn().mockResolvedValue({
        getPrimaryService: vi.fn().mockResolvedValue({ getCharacteristic: vi.fn().mockResolvedValue(events) }),
      }),
    } });
  }
  it.each([false, true])("reusa o SER autorizado sem anúncio ou permite escolher outro (%s)", async choose => {
    const device = savedDevice();
    const requestDevice = vi.fn().mockResolvedValue(device), getDevices = vi.fn().mockResolvedValue([device]);
    vi.stubGlobal("navigator", { bluetooth: { getDevices, requestDevice } });
    const client = new SerClient();
    vi.spyOn(client as unknown as { authorize(): Promise<object> }, "authorize").mockResolvedValue({ type: "authorized" });
    try {
      await client.connectBluetooth(choose);
      expect(device.gatt.connect).toHaveBeenCalledOnce();
      const service = await (await device.gatt.connect()).getPrimaryService();
      const events = await service.getCharacteristic();
      expect(events.stopNotifications).toHaveBeenCalledOnce();
      expect(events.stopNotifications.mock.invocationCallOrder[0]).toBeLessThan(events.startNotifications.mock.invocationCallOrder[0]);
      expect(requestDevice).toHaveBeenCalledTimes(choose ? 1 : 0);
      expect(getDevices).toHaveBeenCalledTimes(choose ? 0 : 1);
    } finally { client.disconnect(); vi.unstubAllGlobals(); }
  });
  it("verifica a conexão periodicamente e cancela ao desconectar", async () => {
    vi.useFakeTimers();
    const client = new SerClient();
    const command = vi.spyOn(client, "command").mockResolvedValue({ type: "transport.pong" });
    try {
      (client as unknown as { startKeepalive(): void }).startKeepalive();
      await vi.advanceTimersByTimeAsync(15000);
      expect(command).toHaveBeenCalledWith("transport.ping", {});
      client.disconnect();
      await vi.advanceTimersByTimeAsync(60000);
      expect(command).toHaveBeenCalledOnce();
    } finally { client.disconnect(); vi.useRealTimers(); }
  });
  it("avisa quando a aba fica oculta e verifica o enlace imediatamente ao voltar", async () => {
    vi.useFakeTimers();
    const page = Object.assign(new EventTarget(), { visibilityState: "visible" });
    vi.stubGlobal("document", page);
    const client = new SerClient();
    const command = vi.spyOn(client, "command").mockResolvedValue({ type: "transport.pong" });
    try {
      (client as unknown as { startKeepalive(background: boolean): void }).startKeepalive(true);
      page.visibilityState = "hidden";
      page.dispatchEvent(new Event("visibilitychange"));
      await Promise.resolve();
      expect(command).toHaveBeenLastCalledWith("transport.ping", { background: true });
      await vi.advanceTimersByTimeAsync(60000);
      expect(command).toHaveBeenCalledTimes(2);
      page.visibilityState = "visible";
      page.dispatchEvent(new Event("visibilitychange"));
      await Promise.resolve();
      expect(command).toHaveBeenLastCalledWith("transport.ping", { background: false });
      client.disconnect();
      page.dispatchEvent(new Event("visibilitychange"));
      await vi.advanceTimersByTimeAsync(60000);
      expect(command).toHaveBeenCalledTimes(3);
    } finally { client.disconnect(); vi.unstubAllGlobals(); vi.useRealTimers(); }
  });
  it("libera a sessão quando a verificação falha", async () => {
    vi.useFakeTimers();
    const client = new SerClient();
    vi.spyOn(client, "command").mockRejectedValue(new Error("Sem resposta"));
    const disconnect = vi.spyOn(client, "disconnect");
    try {
      (client as unknown as { startKeepalive(): void }).startKeepalive();
      await vi.advanceTimersByTimeAsync(15000);
      expect(disconnect).toHaveBeenCalledWith(expect.objectContaining({ message: "Sem resposta" }));
      expect(vi.getTimerCount()).toBe(0);
    } finally { client.disconnect(); vi.useRealTimers(); }
  });
});

it("recusa outra aba sem tocar no rádio e libera a exclusividade quando o seletor é cancelado", async () => {
  let held = false;
  const request = vi.fn(async (_name: string, _options: unknown, callback: (lock: object | null) => Promise<void>) => {
    if (held) return callback(null);
    held = true;
    try { await callback({}); } finally { held = false; }
  });
  let cancel!: (error: Error) => void;
  const requestDevice = vi.fn(() => new Promise((_resolve, reject) => { cancel = reject; }));
  vi.stubGlobal("navigator", { locks: { request }, bluetooth: { requestDevice } });
  const first = new SerClient(), second = new SerClient();
  try {
    const firstAttempt = first.connectBluetooth();
    await vi.waitFor(() => expect(requestDevice).toHaveBeenCalledOnce());
    await expect(second.connectBluetooth()).rejects.toThrow("outra aba");
    expect(requestDevice).toHaveBeenCalledOnce();
    cancel(new Error("Seletor cancelado"));
    await expect(firstAttempt).rejects.toThrow("Seletor cancelado");
    await vi.waitFor(() => expect(held).toBe(false));
  } finally { first.disconnect(); second.disconnect(); vi.unstubAllGlobals(); }
});

it("reconecta ao último SER entre vários autorizados e mantém seu histórico após o sucesso", async () => {
  const events = Object.assign(new EventTarget(), { startNotifications:vi.fn().mockResolvedValue(undefined) });
  function device(id: string) {
    return Object.assign(new EventTarget(), { id, name:`RobotVASF - ${id}`, gatt: { connected:false, disconnect:vi.fn(),
      connect:vi.fn().mockResolvedValue({getPrimaryService:vi.fn().mockResolvedValue({getCharacteristic:vi.fn().mockResolvedValue(events)})}) } });
  }
  const previous = device("last"), other = device("other");
  const requestDevice = vi.fn();
  const setItem = vi.fn();
  vi.stubGlobal("navigator", {bluetooth:{getDevices:vi.fn().mockResolvedValue([other, previous]), requestDevice}});
  vi.stubGlobal("localStorage", {getItem:()=>JSON.stringify({id:"last", name:"RobotVASF - last"}), setItem});
  const client = new SerClient();
  vi.spyOn(client as unknown as {authorize():Promise<object>}, "authorize").mockResolvedValue({type:"authorized"});
  try {
    await expect(SerClient.previousBluetoothDevice()).resolves.toEqual({id:"last", name:"RobotVASF - last"});
    await client.connectBluetooth(false);
    expect(previous.gatt.connect).toHaveBeenCalledOnce();
    expect(other.gatt.connect).not.toHaveBeenCalled();
    expect(requestDevice).not.toHaveBeenCalled();
    expect(setItem).toHaveBeenCalledWith("spw-last-ser-device", JSON.stringify({id:"last", name:"RobotVASF - last"}));
  } finally {client.disconnect(); vi.unstubAllGlobals();}
});

it("não oferece reconexão a um SER cuja permissão foi removida", async () => {
  vi.stubGlobal("navigator", {bluetooth:{getDevices:vi.fn().mockResolvedValue([])}});
  vi.stubGlobal("localStorage", {getItem:()=>JSON.stringify({id:"removed",name:"RobotVASF - antigo"})});
  try { await expect(SerClient.previousBluetoothDevice()).resolves.toBeNull(); }
  finally {vi.unstubAllGlobals();}
});

it("recuperação automática não abre o seletor nem escolhe outro SER se a autorização sumiu", async () => {
  const requestDevice = vi.fn();
  vi.stubGlobal("navigator", {bluetooth:{getDevices:vi.fn().mockResolvedValue([{id:"other", name:"RobotVASF - outro"}]),requestDevice}});
  const client = new SerClient();
  try {
    await expect(client.connect("ble", false, "lost-device")).rejects.toThrow("Use Conectar");
    expect(requestDevice).not.toHaveBeenCalled();
  } finally {client.disconnect();vi.unstubAllGlobals();}
});

it("reativa uma assinatura CCCD em cache após NotPermitted e conclui o hello sem pedir outro dispositivo", async () => {
  let subscribed = false;
  let starts = 0;
  const events = Object.assign(new EventTarget(), {
    value: undefined as DataView | undefined,
    stopNotifications: vi.fn(async () => { subscribed = false; }),
    // Reproduce Chromium reporting a cached subscription without StartNotify.
    startNotifications: vi.fn(async () => { if (++starts > 1) subscribed = true; }),
  });
  const messages: {id:number;type:string}[] = [];
  let partial: number[] = [];
  const command = Object.assign(new EventTarget(), { writeValueWithResponse:vi.fn(async (frame:Uint8Array) => {
    if (!subscribed) throw new DOMException("GATT operation not permitted.", "NotSupportedError");
    if (frame[3] === 0 && frame[4] === 0) partial = [];
    partial.push(...frame.slice(7));
    if (frame[3] * 256 + frame[4] + 1 !== frame[5] * 256 + frame[6]) return;
    const message = JSON.parse(new TextDecoder().decode(new Uint8Array(partial)));
    messages.push(message);
    const reply = new TextEncoder().encode(JSON.stringify({version:1,reply_to:message.id,type:"hello_ack",
      requires_authorization:false,protocol_version:1,limits:{frame_bytes:20,message_bytes:16384},
      transport:{multiplex:true},initial_state:true,modules:[],settings:{name:"SER",hostname:"ser",volume:50},
      metrics:{},execution:{id:null,status:"idle"}}));
    const count = Math.ceil(reply.length / 13);
    for (let i=0;i<count;i++) {
      const bytes = new Uint8Array([1,0,1,i>>8,i&255,count>>8,count&255,...reply.slice(i*13,(i+1)*13)]);
      events.value = new DataView(bytes.buffer);
      events.dispatchEvent(new Event("characteristicvaluechanged"));
    }
  }) });
  const device = Object.assign(new EventTarget(), {name:"RobotVASF - ser",gatt:{connected:true,disconnect:vi.fn(),
    connect:vi.fn().mockResolvedValue({getPrimaryService:vi.fn().mockResolvedValue({
      getCharacteristic:vi.fn(async (uuid:string)=>uuid.includes("0003-") ? events : command),
    })})}});
  const requestDevice = vi.fn().mockResolvedValue(device);
  vi.stubGlobal("navigator", {bluetooth:{requestDevice}});
  const client = new SerClient(); client.requestPin = vi.fn();
  try {
    await expect(client.connectBluetooth(true)).resolves.toMatchObject({type:"hello_ack"});
    expect(events.startNotifications).toHaveBeenCalledTimes(2);
    expect(events.stopNotifications).toHaveBeenCalledTimes(2);
    expect(device.gatt.connect).toHaveBeenCalledOnce();
    expect(requestDevice).toHaveBeenCalledOnce();
    expect(messages).toEqual([expect.objectContaining({id:2,type:"hello"})]);
    expect(client.requestPin).not.toHaveBeenCalled();
  } finally {client.disconnect();vi.unstubAllGlobals();}
});

it("não repete o PIN nem reativa notificações para uma autorização realmente inválida", async () => {
  const events = Object.assign(new EventTarget(), {startNotifications:vi.fn().mockResolvedValue(undefined),stopNotifications:vi.fn().mockResolvedValue(undefined)});
  const device = Object.assign(new EventTarget(), {name:"RobotVASF - ser",gatt:{connected:true,disconnect:vi.fn(),
    connect:vi.fn().mockResolvedValue({getPrimaryService:vi.fn().mockResolvedValue({getCharacteristic:vi.fn().mockResolvedValue(events)})})}});
  vi.stubGlobal("navigator", {bluetooth:{requestDevice:vi.fn().mockResolvedValue(device)}});
  const client = new SerClient(); client.requestPin = vi.fn().mockResolvedValue("1234");
  const command = vi.spyOn(client,"command").mockImplementation(async type => {
    if (type === "hello") return {type:"hello_ack",requires_authorization:true,protocol_version:1,limits:{frame_bytes:20,message_bytes:16384}};
    throw new Error("PIN inválido");
  });
  try {
    await expect(client.connectBluetooth(true)).rejects.toThrow("autorização pelo PIN SER (RobotVASF - ser): PIN inválido");
    expect(client.requestPin).toHaveBeenCalledOnce();
    expect(command).toHaveBeenCalledTimes(2);
    expect(events.startNotifications).toHaveBeenCalledOnce();
    expect(events.stopNotifications).toHaveBeenCalledOnce();
  } finally {client.disconnect();vi.unstubAllGlobals();}
});
