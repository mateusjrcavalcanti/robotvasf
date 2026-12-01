const SERVICE = "9bb70001-6e5f-4d42-9235-764173460001";
const COMMAND = "9bb70002-6e5f-4d42-9235-764173460001";
const EVENT = "9bb70003-6e5f-4d42-9235-764173460001";
export const MAX_MESSAGE_BYTES = 16384;
export const MAX_FRAGMENTS = Math.ceil(MAX_MESSAGE_BYTES / 13);
export const FRAGMENT_TIMEOUT_MS = 5000;

export type SerModule = { address: number; name: string; capabilities: string[] };
type Execution = { id: number | null; program_id?: number | null; status: string; error?: string | null };
export type SerData = { execution_id: number; sequence: number; channel: string;
  value_type: "number" | "string" | "boolean" | "null"; value: string | number | boolean | null };
export type Reply = {
  complete?: boolean; offset?: number; chunk_bytes?: number;
  type: string; message?: string; program_id?: number; execution_id?: number;
  modules?: SerModule[]; execution?: Execution; requires_authorization?: boolean;
  protocol_version?: number; limits?: { frame_bytes: number; message_bytes: number };
};
type GattCharacteristic = EventTarget & {
  value?: DataView;
  startNotifications(): Promise<GattCharacteristic>;
  writeValueWithResponse(value: Uint8Array<ArrayBuffer>): Promise<void>;
};
type GattDevice = EventTarget & { name?: string; gatt?: {
  connected: boolean;
  connect(): Promise<{ getPrimaryService(uuid: string): Promise<{ getCharacteristic(uuid: string): Promise<GattCharacteristic> }> }>;
  disconnect(): void;
} };

export class SerClient {
  constructor(private readonly simulationUrl = import.meta.env?.VITE_SER_SIMULATION_URL ?? "ws://127.0.0.1:8000/simulation/gatt") {}
  requestPin: () => string | null | Promise<string | null> = () => {
    throw new Error("Solicitação do PIN não configurada");
  };
  private socket: WebSocket | null = null;
  private device: GattDevice | null = null;
  private characteristic: GattCharacteristic | null = null;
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
  private waiting = new Map<number, { resolve: (value: Reply) => void; reject: (error: Error) => void; timer: ReturnType<typeof setTimeout> }>();
  onDisconnect = () => {};
  onModules = (_modules: SerModule[]) => {};
  onExecution = (_reply: Reply) => {};
  onData = (_data: SerData) => {};

  private async authorize(): Promise<Reply> {
    const hello = await this.command("hello", {});
    if (!hello.requires_authorization || hello.protocol_version !== 1 ||
        hello.limits?.frame_bytes !== 20 || hello.limits.message_bytes !== MAX_MESSAGE_BYTES) {
      throw new Error("SER não oferece protocolo e limites compatíveis");
    }
    const pin = await this.requestPin();
    if (pin === null) throw new Error("Conexão cancelada");
    const authorized = await this.command("authorize", { pin });
    const status = await this.command("execution.status", {});
    return { ...authorized, execution: status.execution };
  }

  async connectBluetooth() {
    const bluetooth = (navigator as Navigator & { bluetooth?: {
      requestDevice(options: {
        filters: { namePrefix: string }[];
        optionalServices: string[];
      }): Promise<GattDevice>;
    } }).bluetooth;
    if (!bluetooth) throw new Error("Web Bluetooth indisponível neste navegador");
    const device = await bluetooth.requestDevice({
      filters: [{ namePrefix: "RobotVASF" }],
      optionalServices: [SERVICE],
    });
    this.device = device;
    device.addEventListener("gattserverdisconnected", () => {
      if (this.device === device) this.disconnect();
    });
    let stage = "conexão GATT";
    try {
      const server = await device.gatt?.connect();
      if (!server || this.device !== device) throw new Error("Servidor GATT indisponível");
      stage = "descoberta do serviço SER";
      const service = await server.getPrimaryService(SERVICE);
      const events = await service.getCharacteristic(EVENT);
      events.addEventListener("characteristicvaluechanged", () => {
        if (!events.value || this.device !== device) return;
        try {
          const value = events.value;
          this.receive(Array.from(new Uint8Array(value.buffer, value.byteOffset, value.byteLength)));
        } catch (failure) {
          this.disconnect(failure instanceof Error ? failure : new Error("Notificação BLE inválida"));
        }
      });
      stage = "assinatura de notificações e pareamento";
      await events.startNotifications();
      this.characteristic = await service.getCharacteristic(COMMAND);
      stage = "autorização pelo PIN SER";
      return await this.authorize();
    } catch (error) {
      this.disconnect();
      const detail = error instanceof Error ? error.message : String(error);
      throw new Error(`Falha BLE em ${stage} (${device.name ?? "SER"}): ${detail}`);
    }
  }

  async connect(transport: "simulation" | "ble" = "simulation") {
    if (transport === "ble") return this.connectBluetooth();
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
        frame.length < 8 || frame.length > 20 || frame[0] !== 1) throw Error("Quadro SER inválido");
    const transfer = frame[1] * 256 + frame[2];
    const index = frame[3] * 256 + frame[4];
    const count = frame[5] * 256 + frame[6];
    if (index === 0) {
      this.parts = [];
      this.expected = 0;
      this.transfer = transfer;
      this.count = count;
    }
    if (count < 1 || count > MAX_FRAGMENTS || index >= count ||
        transfer !== this.transfer || count !== this.count || index !== this.expected++) throw Error("Sequência SER inválida");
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
    if (!reply || typeof reply !== "object" || reply.version !== 1 || typeof reply.type !== "string") throw Error("Resposta SER inválida");
    if (reply.type === "protocol.error") throw new Error(reply.message);
    if (reply.type === "execution.data") this.onData(reply as SerData);
    if (reply.type === "modules") this.onModules(reply.modules ?? []);
    if (["execution.completed", "execution.failed", "execution.cancelled"].includes(reply.type)) this.onExecution(reply);
    const pending = this.waiting.get(reply.reply_to);
    if (!pending) return;
    clearTimeout(pending.timer);
    this.waiting.delete(reply.reply_to);
    if (reply.type === "error") pending.reject(new Error(reply.message));
    else pending.resolve(reply);
  }

  command(type: string, payload: unknown): Promise<Reply> {
    const socket = this.socket;
    const characteristic = this.characteristic;
    if (!characteristic && (!socket || socket.readyState !== WebSocket.OPEN)) return Promise.reject(new Error("Conecte o SER"));
    const id = ++this.sequence;
    const bytes = new TextEncoder().encode(JSON.stringify({ version: 1, id, type, payload }));
    if (bytes.length > MAX_MESSAGE_BYTES || id > 4294967295) return Promise.reject(new Error("Comando excede os limites da sessão"));
    const count = Math.ceil(bytes.length / 13);
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.disconnect(new Error("SER não respondeu")), 60000);
      this.waiting.set(id, { resolve, reject, timer });
      this.writes = this.writes.then(async () => {
        try {
          for (let index = 0; index < count; index++) {
            if (!this.waiting.has(id)) return;
            const transfer = id % 65535;
            const value = [1, transfer >> 8, transfer & 255, index >> 8, index & 255, count >> 8, count & 255, ...bytes.slice(index * 13, (index + 1) * 13)];
            if (characteristic && this.characteristic === characteristic) {
              await characteristic.writeValueWithResponse(new Uint8Array(value));
            } else if (socket && this.socket === socket && socket.readyState === WebSocket.OPEN) {
              await new Promise<void>((acknowledge, fail) => {
                const deadline = setTimeout(() => fail(new Error("Escrita GATT sem confirmação")), 5000);
                this.acknowledge = { resolve: acknowledge, reject: fail, timer: deadline };
                socket.send(JSON.stringify({ operation: "write", characteristic: COMMAND, value }));
              });
            } else throw new Error("SER desconectado");
          }
        } catch (failure) {
          this.disconnect(failure instanceof Error ? failure : new Error("Falha de escrita GATT"));
        }
      });
    });
  }

  sendInput(execution_id: number, channel: string, value: SerData["value"]) {
    const value_type = value === null ? "null" : typeof value;
    return this.command("execution.input", { execution_id, channel, value_type, value });
  }

  disconnect(reason = new Error("SER desconectado")) {
    const socket = this.socket, device = this.device;
    this.socket = null;
    this.device = null;
    this.characteristic = null;
    if (this.fragmentTimer) clearTimeout(this.fragmentTimer);
    if (this.connectTimer) clearTimeout(this.connectTimer);
    this.fragmentTimer = this.connectTimer = null;
    this.parts = [];
    this.expected = this.count = 0;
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
    socket?.close();
    device?.gatt?.disconnect();
    if (socket || device) this.onDisconnect();
  }
}
