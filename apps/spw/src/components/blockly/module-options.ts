export type HubModuleInfo = {
  address: number;
  kind: string;
  label?: string;
  available: boolean;
  actions?: string[];
  reason?: string | null;
};

const EMPTY_OPTION: [string, string] = ["Nenhum", ""];

let modules: HubModuleInfo[] = [];

export function setHubModules(next: HubModuleInfo[]) {
  modules = Array.isArray(next) ? next : [];
  if (typeof window !== "undefined") window.dispatchEvent(new Event("robotvasf:modules"));
}

function matchesKind(module: HubModuleInfo, kind: string) {
  return module.kind === kind || module.actions?.includes(kind) ||
    (module.kind === "environment" && kind === "ambiental");
}

export function isModuleAvailable(address: string, kind?: string) {
  return modules.some(module => module.available && String(module.address) === address &&
    (!kind || matchesKind(module, kind)));
}

export function clearHubModules() {
  setHubModules([]);
}

export type ModulePreferences = { stepsPerTurn?: number; servoLeft?: number; servoCenter?: number; servoRight?: number };

export function modulePreferences(address: number): ModulePreferences {
  try {
    return JSON.parse(localStorage.getItem("robotvasf:module:" + address) ?? "{}") ?? {};
  } catch {
    return {};
  }
}

export function setModulePreferences(address: number, next: ModulePreferences) {
  localStorage.setItem("robotvasf:module:" + address, JSON.stringify(next));
  window.dispatchEvent(new Event("robotvasf:modules"));
}

export function servoPreset(address: number, side: string): number {
  const config = modulePreferences(address);
  if (side === "left") return config.servoLeft ?? 0;
  if (side === "right") return config.servoRight ?? 180;
  return config.servoCenter ?? 90;
}

export function moduleAddressOptions(kind: string, selected?: string | null): [string, string][] {
  const options = modules
    .filter((module) => matchesKind(module, kind) && module.available)
    .map((module) => {
      const label = module.label?.trim() || `Endereço ${module.address}`;
      return [`${label} (${module.address})`, String(module.address)] as [string, string];
    });

  if (selected && !options.some(option => option[1] === selected)) {
    options.push([`0x${Number(selected).toString(16).padStart(2, "0")} — indisponível`, selected]);
  }
  return options.length > 0 ? options : [EMPTY_OPTION];
}

export function parseModuleAddress(value: string | null | undefined, fallback = 0): number {
  const parsed = Number.parseInt(String(value ?? ""), 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}
