// ============================================================================
// RobotVASF SER — Tipos compartilhados do painel local (kiosk)
// ----------------------------------------------------------------------------
// Estes tipos descrevem o "shape" dos dados que o backend (SER) fornecerá.
// Nesta etapa tudo é mockado, mas as interfaces já refletem a integração real.
// ============================================================================

export type ConnectionState = 'connected' | 'connecting' | 'disconnected' | 'error'

/** Nível semântico usado para colorir pills, tiles e ícones. */
export type StatusLevel = 'ok' | 'warn' | 'err' | 'info' | 'idle'

/** Estado geral do sistema exibido na barra superior e no widget principal. */
export interface SystemStatus {
  hostname: string
  online: boolean
  /** Estado do backend SER (processo principal do robô). */
  backend: ConnectionState
  /** Uso de CPU em porcentagem (0-100). */
  cpu: number
  /** Uso de memória em porcentagem (0-100). */
  memory: number
  /** Armazenamento formatado (ex.: "2.4 GB / 32 GB"). */
  storage?: string
  /** Temperatura do SoC em °C. */
  temperature: number
  /** Nível de bateria em porcentagem, ou null se alimentado pela rede. */
  battery: number | null
  /** Tempo ligado, já formatado (ex.: "3h 12m"). */
  uptime: string
  firmware: string
  buildDate: string
  /** IP da interface ativa. */
  ip?: string
}

export interface RemoteTransportStatus {
  id: 'cloud' | 'p2p'
  label: string
  available: boolean
  announced: boolean
  running: boolean
  connected: boolean
  reason?: string | null
  details: Record<string, unknown>
}

/** Rede Wi-Fi detectada pelo scan. */
export interface WifiNetwork {
  id: string
  ssid: string
  /** Intensidade do sinal em porcentagem (0-100). */
  signal: number
  secured: boolean
  connected: boolean
  /** Rede conhecida/salva (permite "esquecer"). */
  saved: boolean
}

export type BluetoothDeviceKind = 'phone' | 'computer' | 'audio' | 'input' | 'generic'

/** Dispositivo Bluetooth/BLE encontrado ou pareado. */
export interface BluetoothDevice {
  id: string
  name: string
  kind: BluetoothDeviceKind
  /** True para dispositivos BLE, false para Bluetooth clássico. */
  ble: boolean
  paired: boolean
  connected: boolean
  /** RSSI aproximado em porcentagem (0-100). */
  signal: number
}

export type PairingPhase = 'idle' | 'waiting' | 'connected' | 'expired'

/** Estado do fluxo de pareamento com o SPW/IDE. */
export interface PairingState {
  phase: PairingPhase
  /** PIN de 6 dígitos exibido em destaque. */
  pin: string
  /** Segundos restantes até o PIN expirar. */
  expiresIn: number
  /** Conteúdo que o QR code representaria (placeholder por enquanto). */
  qrPayload: string
  /** Nome do dispositivo que se conectou, quando phase === 'connected'. */
  peerName?: string
}

export type ServiceState = 'running' | 'stopped' | 'failed' | 'restarting'

/** Serviço do sistema (systemd-like) exibido na tela de Serviços. */
export interface ServiceStatus {
  id: string
  name: string
  description: string
  state: ServiceState
  /** True se o serviço é essencial para a operação do robô. */
  essential: boolean
}

export type LogLevel = 'info' | 'warn' | 'error' | 'debug'

/** Entrada de log usada no diagnóstico. */
export interface DiagnosticLogEntry {
  id: string
  timestamp: string
  level: LogLevel
  source: string
  message: string
}

/** Informações de acesso/rede exibidas no diagnóstico. */
export interface NetworkAddress {
  label: string
  value: string
}

// ---------------------------------------------------------------------------
// Callbacks — implementados de verdade depois (WebSocket/API). Aqui são mocks.
// ---------------------------------------------------------------------------
export interface KioskCallbacks {
  onStartPairing: () => void
  onCancelPairing: () => void
  onRegeneratePin: () => void
  onRefreshWifi: () => void
  onConnectWifi: (networkId: string, password?: string) => void
  onForgetWifi: (networkId: string) => void
  onStartBluetoothPairing: () => void
  onStopBluetoothPairing: () => void
  onConnectDevice: (deviceId: string) => void
  onDisconnectDevice: (deviceId: string) => void
  onRestartService: (serviceId: string) => void
  onViewServiceLogs: (serviceId: string) => void
  onCopyDiagnostics: () => void
  onReloadKiosk: () => void
  onReboot: () => void
  onShutdown: () => void
}

export interface AuthorizedClient {
  id: string
  name: string
  requesterId?: string | null
  createdAt?: string
  lastUsedAt?: string
  expiresAt?: string
  refreshExpiresAt?: string
  expired?: boolean
}

export type ScreenId =
  | 'home'
  | 'wifi'
  | 'bluetooth'
  | 'services'
  | 'diagnostics'
  | 'clients'
