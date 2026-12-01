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

export function isModuleAvailable(address: string, kind?: string) {
  return modules.some(module => module.available && String(module.address) === address &&
    (!kind || module.kind === kind || module.actions?.includes(kind)));
}

export function clearHubModules() {
  setHubModules([]);
}

export function moduleAddressOptions(kind: string, selected?: string | null): [string, string][] {
  const options = modules
    .filter((module) => (module.kind === kind || module.actions?.includes(kind)) && module.available)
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
