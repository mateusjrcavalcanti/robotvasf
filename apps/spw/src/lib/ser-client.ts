import { readLastSerDevice, writeLastSerDevice, type LastSerDevice } from "./storage";
import { SerStateStore } from "./ser-state";
import type { SerProjectSummary, SerFileEntry } from "./ser-projects";
import type { SerVisionCapabilities } from "./vision";
import type { ProgramV1 } from "./generated/program-v1";
import { prepareProgramForSer, type ProgramCapabilities } from "./program-compat";

const SERVICE = "9bb70001-6e5f-4d42-9235-764173460001";
const COMMAND = "9bb70002-6e5f-4d42-9235-764173460001";
const EVENT = "9bb70003-6e5f-4d42-9235-764173460001";
export const MAX_MESSAGE_BYTES = 16384;
export const MAX_FRAGMENTS = Math.ceil(MAX_MESSAGE_BYTES / 13);
export const FRAGMENT_TIMEOUT_MS = 45000;

async function gattDeadline<T>(operation: Promise<T>, stage: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      operation,
      new Promise<never>((_resolve, reject) => {
        timer = setTimeout(() => reject(new Error(`Tempo limite em ${stage}`)), 12000);
      }),
    ]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

export type SerModule = { address: number; name: string; capabilities: string[]; infrared_channels?: number };
export type SerAsset = { name: string; sha256: string; size: number; kind: "images" | "videos" | "audio" };
export type SerReading = { address: number; name?: string; values?: Record<string, unknown>; units?: Record<string, string>; error?: string };
export type SerOrientation = { roll_deg: number; pitch_deg: number; acceleration_m_s2: number[]; gyroscope_deg_s: number[] };
export type SerAudioCapture = { samples: number; peak: number; sample_rate: number; seconds: number };
export type SerCameraBox = { x: number; y: number; width: number; height: number };
export type SerCameraDetection = { label: string; confidence: number; x: number; y: number; box?: SerCameraBox };
export type SerCameraPreview = { mime: string; data: string };
export type NativeDeviceStatus = { available: boolean | null; detail?: string | null };
export type SerInfo = { native_devices?: Record<string, NativeDeviceStatus>; settings: { name: string; hostname: string; volume: number | null }; metrics: {
  cpu: number | null; memory: number | null; temperature: number | null; uptime_seconds: number | null;
}; network: { wifi?: string; wifi_network?: { ssid?: string } | null }; ip: string | null; modules: SerModule[];
  orientation?: SerOrientation | null; orientation_error?: string | null;
  vision?: SerVisionCapabilities | null };
type Execution = { id: number | null; program_id?: number | null; status: string; error?: string | null };
export type SerData = { execution_id: number; sequence: number; channel: string;
  value_type: "number" | "string" | "boolean" | "null"; value: string | number | boolean | null };
export type Reply = {
  partial?: boolean;
  complete?: boolean; offset?: number; chunk_bytes?: number;
  orientation?: SerOrientation | null; orientation_error?: string | null;
  initial_state?: boolean;
  transport?: { multiplex?: boolean; transfer_window?: boolean; keepalive?: boolean; background_keepalive?: boolean };
  info?: Partial<SerInfo>;
  device_id?: string;
  type: string; message?: string; program_id?: number; execution_id?: number;
  modules?: SerModule[]; execution?: Execution; requires_authorization?: boolean;
  protocol_version?: number; limits?: { frame_bytes: number; message_bytes: number };
  program_versions?: number[]; program_features?: string[];
  program_limits?: { nodes: number; depth: number };
  settings?: SerInfo["settings"]; metrics?: SerInfo["metrics"]; network?: SerInfo["network"];
  ip?: string | null; networks?: { ssid: string; signal?: number }[];
  assets?: SerAsset[];
  capture?: SerAudioCapture;
  projects?: SerProjectSummary[]; entries?: SerFileEntry[];
  data?: string; total?: number;
  readings?: SerReading[]; timestamp?: number;
  vision?: SerVisionCapabilities;
  detections?: SerCameraDetection[];
  image?: SerCameraPreview | null;
};
type GattCharacteristic = EventTarget & {
  value?: DataView;
  startNotifications(): Promise<GattCharacteristic>;
  stopNotifications?(): Promise<GattCharacteristic>;
  writeValueWithResponse(value: Uint8Array<ArrayBuffer>): Promise<void>;
};
type GattDevice = EventTarget & { id?: string; name?: string; gatt?: {
  connected: boolean;
  connect(): Promise<{ getPrimaryService(uuid: string): Promise<{ getCharacteristic(uuid: string): Promise<GattCharacteristic> }> }>;
  disconnect(): void;
} };

export class SerClient {
  readonly state = new SerStateStore();

  async refreshInfo() {
    const info = await this.command("device.info", {});
    if (!info.settings || !info.metrics) throw Error("O SER não retornou um estado inicial válido.");
    this.state.accept(info);
    return info;
  }
  constructor(private readonly simulationUrl = import.meta.env?.VITE_SER_SIMULATION_URL ?? "ws://127.0.0.1:8000/simulation/gatt") {}
  requestPin: () => string | null | Promise<string | null> = () => {
    throw new Error("Solicitação do PIN não configurada");
  };
  private programCapabilities: ProgramCapabilities = {};

  prepareProgram(program: ProgramV1): ProgramV1 {
    return prepareProgramForSer(program, this.programCapabilities);
  }
  private socket: WebSocket | null = null;
  private device: GattDevice | null = null;
  private characteristic: GattCharacteristic | null = null;
  private eventCharacteristic: GattCharacteristic | null = null;
  private eventListener: EventListener | null = null;
  private handshaking = false;
  private keepaliveTimer: ReturnType<typeof setTimeout> | null = null;
  private keepaliveVisibilityListener: (() => void) | null = null;
  private connectionGeneration = 0;
  private releaseBluetoothLock: (() => void) | null = null;
  private sequence = 0;
  private parts: number[] = [];
  private expected = 0;
  private count = 0;
  private transfer = 0;
  private fragmentTimer: ReturnType<typeof setTimeout> | null = null;
  private connectTimer: ReturnType<typeof setTimeout> | null = null;
  private connectReject: ((error: Error) => void) | null = null;
  private acknowledge: { resolve: () => void; reject: (error: Error) => void; timer: ReturnType<typeof setTimeout> } | null = null;
  private writes = Promise.resolve();
  private frameBytes = 20;
  private multiplex = false;
  private transferWindow = false;
  private windowUsers = new Set<symbol>();
  private windowReady: Promise<Reply> | null = null;
  private fragments = new Map<number, { count: number; next: number; bytes: number[]; timer: ReturnType<typeof setTimeout> }>();
  private waiting = new Map<number, { resolve: (value: Reply) => void; reject: (error: Error) => void; timer: ReturnType<typeof setTimeout> }>();
  onDisconnect = (_reason?: Error) => {};
  onModules = (_modules: SerModule[]) => {};
  onExecution = (_reply: Reply) => {};
  onData = (_data: SerData) => {};
  onOrientation = (_orientation: SerOrientation | null, _error?: string) => {};
  onReadings = (_readings: SerReading[], _timestamp: number) => {};

  private async authorize(options: {
    restoreNotifications?: () => Promise<void>;
    onStage?: (stage: string) => void;
  } = {}): Promise<Reply> {
    this.multiplex = true;
    options.onStage?.("negociação do protocolo SER");
    let hello: Reply;
    try {
      hello = await this.command("hello", { multiplex: true });
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error);
      if (!options.restoreNotifications || !/GATT operation not permitted|org\.bluez\.Error\.NotPermitted/i.test(detail)) throw error;
      // A cached CCCD may make Chromium resolve startNotifications without
      // invoking StartNotify on the peripheral. Now that this characteristic
      // is subscribed locally, stop/start performs a real CCCD transition.
      await options.restoreNotifications();
      options.onStage?.("negociação do protocolo SER");
      hello = await this.command("hello", { multiplex: true });
    }
    if (typeof hello.requires_authorization !== "boolean" || hello.protocol_version !== 1 ||
        !Number.isInteger(hello.limits?.frame_bytes) || hello.limits!.frame_bytes < 20 || hello.limits!.frame_bytes > 244 || hello.limits!.message_bytes !== MAX_MESSAGE_BYTES) {
      throw new Error("SER não oferece protocolo e limites compatíveis");
    }
    this.frameBytes = hello.limits!.frame_bytes;
    this.multiplex = hello.transport?.multiplex === true;
    this.transferWindow = hello.transport?.transfer_window === true;
    this.programCapabilities = { program_versions: hello.program_versions,
      program_features: hello.program_features, program_limits: hello.program_limits };
    let authorized = hello;
    if (hello.requires_authorization) {
      options.onStage?.("autorização pelo PIN SER");
      const pin = await this.requestPin();
      if (pin === null) throw new Error("Conexão cancelada");
      authorized = await this.command("authorize", { pin });
    }
    const initial = { ...hello, ...authorized };
    if (initial.initial_state && Array.isArray(initial.modules) && initial.settings && initial.metrics && initial.execution) {
      this.state.accept({ ...initial, type: "device.info" });
      return initial;
    }
    options.onStage?.("carregamento do estado inicial SER");
    const inventory = await this.command("modules.list", {});
    if (!Array.isArray(inventory.modules)) throw Error("O SER não retornou um inventário de módulos válido.");
    this.state.accept({ ...hello, ...authorized, modules: inventory.modules });
    await this.refreshInfo();
    const status = await this.command("execution.status", {});
    return { ...hello, ...authorized, modules: this.state.getSnapshot().modules, execution: status.execution };
  }

  static async previousBluetoothDevice(): Promise<LastSerDevice | null> {
    const bluetooth = (navigator as Navigator & { bluetooth?: { getDevices?(): Promise<GattDevice[]> } }).bluetooth;
    if (!bluetooth?.getDevices) return null;
    try {
      const devices = (await bluetooth.getDevices()).filter(device => device.name?.startsWith("RobotVASF"));
      const previous = readLastSerDevice();
      const device = devices.find(device => device.id === previous?.id) ?? (devices.length === 1 ? devices[0] : undefined);
      return device?.id ? { id: device.id, name: device.name ?? "SER" } : null;
    } catch { return null; }
  }

  get bluetoothDevice(): LastSerDevice | null {
    return this.device?.id ? { id: this.device.id, name: this.device.name ?? "SER" } : null;
  }

  async connectBluetooth(chooseDevice = false, reconnectDeviceId?: string) {
    // BlueZ identifies the computer, not individual browser tabs. Serializing
    // tabs avoids mixing independent command IDs on the same GATT session.
    if (navigator.locks) {
      await new Promise<void>((resolve, reject) => {
        void navigator.locks.request("robotvasf-ser-ble", { ifAvailable: true }, async lock => {
          if (!lock) {
            reject(new Error("O SER já está em uso em outra aba do SPW. Desconecte nessa aba antes de conectar aqui."));
            return;
          }
          await new Promise<void>(release => { this.releaseBluetoothLock = release; resolve(); });
        }).catch(reject);
      });
    }
    try {
      const reply = await this.openBluetooth(chooseDevice, reconnectDeviceId);
      if (this.bluetoothDevice) writeLastSerDevice(this.bluetoothDevice);
      return reply;
    } catch (error) {
      this.disconnect();
      throw error;
    }
  }

  private async openBluetooth(chooseDevice: boolean, reconnectDeviceId?: string) {
    const bluetooth = (navigator as Navigator & { bluetooth?: {
      getDevices?(): Promise<GattDevice[]>;
      requestDevice(options: {
        filters: { namePrefix: string }[];
        optionalServices: string[];
      }): Promise<GattDevice>;
    } }).bluetooth;
    if (!bluetooth) throw new Error("Web Bluetooth indisponível neste navegador");
    // A connected peripheral may stop advertising and disappear from the chooser.
    // Reuse permission to the sole known SER; choosing another remains explicit.
    const known = !chooseDevice && bluetooth.getDevices
      ? (await bluetooth.getDevices()).filter(item => item.name?.startsWith("RobotVASF")) : [];
    const previous = readLastSerDevice();
    const remembered = reconnectDeviceId
      ? known.find(device => device.id === reconnectDeviceId)
      : known.find(device => device.id === previous?.id) ?? (known.length === 1 ? known[0] : undefined);
    if (reconnectDeviceId && !remembered) {
      throw new Error("O SER da sessão anterior não está autorizado. Use Conectar para escolher um dispositivo.");
    }
    const device = remembered ?? await bluetooth.requestDevice({
      filters: [{ namePrefix: "RobotVASF" }],
      optionalServices: [SERVICE],
    });
    this.device = device;
    let discovering = true;
    device.addEventListener("gattserverdisconnected", () => {
      if (this.device === device && !discovering) this.disconnect();
    });
    let stage = "conexão GATT";
    try {
      for (let retry = 0; retry < 2; retry++) {
      try {
      const discover = async () => {
        stage = "conexão GATT";
        const server = device.gatt ? await gattDeadline(device.gatt.connect(), stage) : null;
        if (!server || this.device !== device) throw new Error("Servidor GATT indisponível");
        stage = "descoberta do serviço SER";
        return gattDeadline(server.getPrimaryService(SERVICE), stage);
      };
      let service;
      for (let attempt = 0; ; attempt++) {
        try {
          service = await discover();
          break;
        } catch (error) {
          if (!(error instanceof Error) || error.name !== "NetworkError" || this.device !== device || attempt >= 1) throw error;
          device.gatt?.disconnect();
          await new Promise(resolve => setTimeout(resolve, 750 * 2 ** attempt));
          if (this.device !== device) throw error;
        }
      }
      discovering = false;
      stage = "descoberta das notificações SER";
      const events = await gattDeadline(service.getCharacteristic(EVENT), stage);
      // Chromium can retain a subscription when another page keeps the physical link.
      // Reset it before attaching a new session, so hello replies reach this client.
      if (events.stopNotifications) {
        stage = "reinicialização das notificações SER";
        await gattDeadline(events.stopNotifications(), stage);
      }
      const listener = () => {
        if (!events.value || this.device !== device) return;
        try {
          const value = events.value;
          this.receive(Array.from(new Uint8Array(value.buffer, value.byteOffset, value.byteLength)));
        } catch (failure) {
          this.disconnect(failure instanceof Error ? failure : new Error("Notificação BLE inválida"));
        }
      };
      events.addEventListener("characteristicvaluechanged", listener);
      this.eventCharacteristic = events;
      this.eventListener = listener;
      stage = "assinatura de notificações e pareamento";
      await gattDeadline(events.startNotifications(), stage);
      stage = "descoberta do canal de comandos SER";
      this.characteristic = await gattDeadline(service.getCharacteristic(COMMAND), stage);
      this.handshaking = true;
      const reply = await this.authorize({
        onStage: value => { stage = value; },
        restoreNotifications: events.stopNotifications ? async () => {
          stage = "reativação das notificações SER";
          if (this.device !== device) throw new Error("Conexão cancelada");
          await gattDeadline(events.stopNotifications!(), stage);
          if (this.device !== device) throw new Error("Conexão cancelada");
          await gattDeadline(events.startNotifications(), stage);
        } : undefined,
      });
      this.handshaking = false;
      if (reply.transport?.keepalive) this.startKeepalive(reply.transport.background_keepalive === true);
      return reply;
      } catch (error) {
        this.handshaking = false;
        discovering = true;
        if (this.eventCharacteristic && this.eventListener) {
          this.eventCharacteristic.removeEventListener("characteristicvaluechanged", this.eventListener);
        }
        this.eventCharacteristic = null;
        this.eventListener = null;
        this.characteristic = null;
        device.gatt?.disconnect();
        const detail = error instanceof Error ? error.message : String(error);
        if (retry === 1 || this.device !== device || !/GATT Error Unknown|Tempo limite ao escrever quadro BLE/i.test(detail)) {
          throw error;
        }
        this.sequence = 0;
        this.parts = [];
        this.expected = this.count = 0;
        this.writes = Promise.resolve();
        await new Promise(resolve => setTimeout(resolve, 1500 * (retry + 1)));
      }
      }
      throw new Error("Reconexão GATT esgotada");
    } catch (error) {
      this.disconnect();
      const detail = error instanceof Error ? error.message : String(error);
      throw new Error(`Falha BLE em ${stage} (${device.name ?? "SER"}): ${detail}`);
    }
  }

  async connect(transport: "simulation" | "ble" = "simulation", chooseDevice = false, reconnectDeviceId?: string) {
    if (transport === "ble") return reconnectDeviceId ? this.connectBluetooth(false, reconnectDeviceId)
      : chooseDevice ? this.connectBluetooth(true) : this.connectBluetooth();
    const socket = new WebSocket(this.simulationUrl);
    this.socket = socket;
    return new Promise<Reply>((resolve, reject) => {
      this.connectReject = reject;
      this.connectTimer = setTimeout(() => this.disconnect(new Error("Tempo de conexão com o SER esgotado")), 10000);
      socket.onerror = () => { if (this.socket === socket) this.disconnect(new Error("SER indisponível")); };
      socket.onclose = () => { if (this.socket === socket) this.disconnect(); };
      socket.onopen = () => socket.send(JSON.stringify({ operation: "discover" }));
      socket.onmessage = ({ data }) => {
        if (this.socket !== socket) return;
        try {
          const packet = JSON.parse(data);
          if (packet.operation === "discovered") {
            if (packet.service !== SERVICE || packet.command !== COMMAND || packet.event !== EVENT) throw Error("Serviço incompatível");
            socket.send(JSON.stringify({ operation: "subscribe", characteristic: EVENT }));
          } else if (packet.operation === "subscribed") {
            if (this.connectTimer) clearTimeout(this.connectTimer);
            this.connectTimer = null;
            void this.authorize().then(reply => {
              this.connectReject = null;
              resolve(reply);
            }, error => {
              reject(error);
              this.disconnect();
            });
          } else if (packet.operation === "notification") {
            this.receive(packet.value);
          } else if (packet.operation === "write_ack" && this.acknowledge) {
            const ack = this.acknowledge;
            this.acknowledge = null;
            clearTimeout(ack.timer);
            ack.resolve();
          }
        } catch (error) {
          this.disconnect(error instanceof Error ? error : new Error("Resposta GATT inválida"));
        }
      };
    });
  }

  private receive(frame: number[]) {
    if (!Array.isArray(frame) || frame.some(byte => !Number.isInteger(byte) || byte < 0 || byte > 255) ||
        frame.length < 8 || frame.length > 244 || frame[0] !== 1) throw Error("Quadro SER inválido");
    const transfer = frame[1] * 256 + frame[2];
    const index = frame[3] * 256 + frame[4];
    const count = frame[5] * 256 + frame[6];
    if (this.multiplex) {
      const previous = this.fragments.get(transfer);
      if (index === 0) {
        if (previous) clearTimeout(previous.timer);
        else if (this.fragments.size >= 8) throw Error("Excesso de transferências SER simultâneas");
        this.fragments.set(transfer, { count, next: 0, bytes: [], timer: setTimeout(() => this.fragments.delete(transfer), FRAGMENT_TIMEOUT_MS) });
      }
      const partial = this.fragments.get(transfer);
      if (!partial) return;
      if (count < 1 || count > MAX_FRAGMENTS || count !== partial.count || index !== partial.next || index >= count) {
        clearTimeout(partial.timer);
        this.fragments.delete(transfer);
        throw Error("Sequência SER inválida");
      }
      partial.bytes.push(...frame.slice(7));
      if (partial.bytes.length > MAX_MESSAGE_BYTES) throw Error("Mensagem SER excede 16384 bytes");
      partial.next++;
      clearTimeout(partial.timer);
      if (partial.next !== count) {
        partial.timer = setTimeout(() => this.fragments.delete(transfer), FRAGMENT_TIMEOUT_MS);
        return;
      }
      this.fragments.delete(transfer);
      this.acceptReply(JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(partial.bytes))));
      return;
    }
    if (index === 0) {
      this.parts = [];
      this.expected = 0;
      this.transfer = transfer;
      this.count = count;
    }
    if (index !== 0 && this.count === 0) return;
    if (count < 1 || count > MAX_FRAGMENTS || index >= count ||
        transfer !== this.transfer || count !== this.count || index !== this.expected) {
      this.parts = [];
      this.expected = this.count = 0;
      return;
    }
    this.expected++;
    this.parts.push(...frame.slice(7));
    if (this.parts.length > MAX_MESSAGE_BYTES) throw Error("Mensagem SER excede 16384 bytes");
    if (this.fragmentTimer) clearTimeout(this.fragmentTimer);
    this.fragmentTimer = null;
    if (this.expected !== count) {
      this.fragmentTimer = setTimeout(() => this.disconnect(new Error("Transferência SER expirada")), FRAGMENT_TIMEOUT_MS);
      return;
    }
    const reply = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(this.parts)));
    this.parts = [];
    this.expected = this.count = 0;
    this.acceptReply(reply);
  }

  private acceptReply(reply: Reply & Partial<SerData> & { version?: number; reply_to?: number }) {
    if (!reply || typeof reply !== "object" || reply.version !== 1 || typeof reply.type !== "string") throw Error("Resposta SER inválida");
    if (reply.type === "protocol.error") throw new Error(reply.message);
    this.state.accept(reply as Reply);
    if (reply.type === "execution.data") this.onData(reply as SerData);
    if (reply.type === "orientation.changed") this.onOrientation(reply.orientation ?? null, reply.orientation_error ?? undefined);
    if (reply.type === "sensor.readings") this.onReadings(reply.readings ?? [], reply.timestamp ?? 0);
    if (reply.type === "modules") this.onModules(reply.modules ?? []);
    if (["execution.completed", "execution.failed", "execution.cancelled"].includes(reply.type)) this.onExecution(reply);
    const pending = reply.reply_to === undefined ? undefined : this.waiting.get(reply.reply_to);
    if (!pending) return;
    clearTimeout(pending.timer);
    this.waiting.delete(reply.reply_to!);
    if (reply.type === "error") pending.reject(new Error(reply.message));
    else pending.resolve(reply);
  }

  async command(type: string, payload: unknown): Promise<Reply> {
    // A bounded lease recovers automatically after a refresh or failed transfer.
    // Keep confirmations/control alive; only ordinary telemetry is paused.
    if (this.transferWindow && type !== "transport.window" && JSON.stringify(payload).length > 2048) {
      const token = Symbol();
      this.windowUsers.add(token);
      if (!this.windowReady) this.windowReady = this.sendCommand("transport.window", { active: true });
      try {
        await this.windowReady;
        return await this.sendCommand(type, payload);
      }
      finally {
        if (this.windowUsers.delete(token) && this.windowUsers.size === 0) {
          this.windowReady = null;
          if (this.characteristic || this.socket?.readyState === WebSocket.OPEN) {
            await this.sendCommand("transport.window", { active: false });
          }
        }
      }
    }
    return this.sendCommand(type, payload);
  }

  private sendCommand(type: string, payload: unknown): Promise<Reply> {
    const socket = this.socket;
    const characteristic = this.characteristic;
    if (!characteristic && (!socket || socket.readyState !== WebSocket.OPEN)) return Promise.reject(new Error("Conecte o SER"));
    const id = ++this.sequence;
    const bytes = new TextEncoder().encode(JSON.stringify({ version: 1, id, type, payload }));
    if (bytes.length > MAX_MESSAGE_BYTES || id > 4294967295) return Promise.reject(new Error("Comando excede os limites da sessão"));
    const payloadBytes = this.frameBytes - 7;
    const count = Math.ceil(bytes.length / payloadBytes);
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        const pending = this.waiting.get(id);
        if (!pending || pending.reject !== reject) return;
        if (this.handshaking) {
          this.waiting.delete(id);
          reject(new Error("SER não respondeu durante a conexão"));
        } else this.disconnect(new Error("SER não respondeu"));
      }, this.handshaking ? 20000 : type === "transport.ping" && typeof payload === "object" && payload !== null && "background" in payload && payload.background === true ? 1800000 : 180000);
      this.waiting.set(id, { resolve, reject, timer });
      this.writes = this.writes.then(async () => {
        try {
          for (let index = 0; index < count; index++) {
            if (!this.waiting.has(id)) return;
            const transfer = id % 65535;
            const value = [1, transfer >> 8, transfer & 255, index >> 8, index & 255, count >> 8, count & 255, ...bytes.slice(index * payloadBytes, (index + 1) * payloadBytes)];
            if (characteristic && this.characteristic === characteristic) {
              const bytes = new Uint8Array(value);
              let timeout: ReturnType<typeof setTimeout> | undefined;
              try {
                await Promise.race([
                  characteristic.writeValueWithResponse(bytes),
                  new Promise<never>((_resolve, reject) => {
                    timeout = setTimeout(() => reject(new Error("Tempo limite ao escrever quadro BLE")), this.handshaking ? 12000 : 30000);
                  }),
                ]);
              } finally {
                if (timeout) clearTimeout(timeout);
              }
            } else if (socket && this.socket === socket && socket.readyState === WebSocket.OPEN) {
              await new Promise<void>((acknowledge, fail) => {
                const deadline = setTimeout(() => fail(new Error("Escrita GATT sem confirmação")), 5000);
                this.acknowledge = { resolve: acknowledge, reject: fail, timer: deadline };
                socket.send(JSON.stringify({ operation: "write", characteristic: COMMAND, value }));
              });
            } else throw new Error("SER desconectado");
          }
        } catch (failure) {
          const reason = failure instanceof Error ? failure : new Error("Falha de escrita GATT");
          const pending = this.waiting.get(id);
          if (this.handshaking && pending?.reject === reject) {
            clearTimeout(pending.timer);
            this.waiting.delete(id);
            reject(reason);
          } else if (!this.handshaking && pending?.reject === reject) this.disconnect(reason);
        }
      });
    });
  }

  sendInput(execution_id: number, channel: string, value: SerData["value"]) {
    const value_type = value === null ? "null" : typeof value;
    return this.command("execution.input", { execution_id, channel, value_type, value });
  }

  private startKeepalive(backgroundSupported = false) {
    const generation = this.connectionGeneration;
    const page = typeof document === "undefined" ? null : document;
    const hidden = () => backgroundSupported && page?.visibilityState === "hidden";
    let latestProbe = 0;
    const schedule = () => {
      this.keepaliveTimer = setTimeout(() => { void probe(); }, hidden() ? 60000 : 15000);
    };
    const probe = async () => {
      const current = ++latestProbe;
      if (this.keepaliveTimer) clearTimeout(this.keepaliveTimer);
      this.keepaliveTimer = null;
      try {
        await this.command("transport.ping", backgroundSupported ? { background: hidden() } : {});
        if (generation === this.connectionGeneration && current === latestProbe) schedule();
      } catch (error) {
        if (generation === this.connectionGeneration) {
          this.disconnect(error instanceof Error ? error : new Error("SER não respondeu à verificação de conexão"));
        }
      }
    };
    if (backgroundSupported && page) {
      this.keepaliveVisibilityListener = () => { void probe(); };
      page.addEventListener("visibilitychange", this.keepaliveVisibilityListener);
    }
    if (hidden()) void probe();
    else schedule();
  }

  disconnect(reason = new Error("SER desconectado")) {
    this.connectionGeneration++;
    if (this.keepaliveTimer) clearTimeout(this.keepaliveTimer);
    this.keepaliveTimer = null;
    if (this.keepaliveVisibilityListener && typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", this.keepaliveVisibilityListener);
    }
    this.keepaliveVisibilityListener = null;
    const release = this.releaseBluetoothLock;
    this.releaseBluetoothLock = null;
    release?.();
    const socket = this.socket, device = this.device;
    if (this.eventCharacteristic && this.eventListener) {
      this.eventCharacteristic.removeEventListener("characteristicvaluechanged", this.eventListener);
    }
    this.eventCharacteristic = null;
    this.eventListener = null;
    this.handshaking = false;
    this.socket = null;
    this.device = null;
    this.characteristic = null;
    if (this.fragmentTimer) clearTimeout(this.fragmentTimer);
    if (this.connectTimer) clearTimeout(this.connectTimer);
    this.fragmentTimer = this.connectTimer = null;
    this.parts = [];
    this.expected = this.count = 0;
    this.frameBytes = 20;
    this.multiplex = this.transferWindow = false;
    this.windowUsers.clear();
    this.windowReady = null;
    for (const partial of this.fragments.values()) clearTimeout(partial.timer);
    this.fragments.clear();
    const reject = this.connectReject;
    this.connectReject = null;
    reject?.(reason);
    if (this.acknowledge) {
      clearTimeout(this.acknowledge.timer);
      this.acknowledge.reject(reason);
      this.acknowledge = null;
    }
    for (const pending of this.waiting.values()) {
      clearTimeout(pending.timer);
      pending.reject(reason);
    }
    this.waiting.clear();
    this.writes = Promise.resolve();
    this.state.clear();
    socket?.close();
    device?.gatt?.disconnect();
    if (socket || device) this.onDisconnect(reason);
  }
}
