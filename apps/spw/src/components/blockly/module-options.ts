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
}

export function clearHubModules() {
  setHubModules([]);
}

export function moduleAddressOptions(kind: string): [string, string][] {
  const options = modules
    .filter((module) => module.kind === kind && module.available)
    .map((module) => {
      const label = module.label?.trim() || `Endereço ${module.address}`;
      return [`${label} (${module.address})`, String(module.address)] as [string, string];
    });

  return options.length > 0 ? options : [EMPTY_OPTION];
}

export function parseModuleAddress(value: string | null | undefined, fallback = 0): number {
  const parsed = Number.parseInt(String(value ?? ""), 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}
