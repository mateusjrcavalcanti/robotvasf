import { z } from "zod";
import { catalog } from "../components/blockly/block-catalog";
import type { SerModule } from "./ser-client";

export const MODULE_KINDS = { infravermelho: "Infravermelho", ambiental: "Ambiental", servomotor: "Servomotor", motor_de_passo: "Motor de passo" } as const;
export type ModuleKind = keyof typeof MODULE_KINDS;
export const resourceSchema = z.object({ id: z.string().regex(/^[a-zA-Z][\w-]{0,63}$/), name: z.string().trim().min(1).max(64), kind: z.enum(["infravermelho", "ambiental", "servomotor", "motor_de_passo"]) });
export type ModuleResource = z.infer<typeof resourceSchema>;
export type ModuleBinding = { address: number; channel: number };
export type ModuleBindings = Record<string, ModuleBinding>;
export type ModuleWorkspace = { moduleResources?: { version: 1; key?: string; items: ModuleResource[] }; [key: string]: unknown };
const normalizeKind = (kind: string) => (kind === "environment" ? "ambiental" : kind) as ModuleKind;
export function resourcesOf(workspace: Record<string, unknown>): ModuleResource[] {
  const result = z.object({ version: z.literal(1), items: z.array(resourceSchema).max(32), key: z.string().uuid().optional() }).optional().parse(workspace.moduleResources);
  const items = result?.items ?? [];
  if (new Set(items.map(item => item.id)).size !== items.length) throw Error("Há IDs de módulos repetidos no projeto.");
  return items;
}
export function usedResources(workspace: Record<string, unknown>) {
  const used = new Set<string>();
  function visit(value: unknown) {
    if (!value || typeof value !== "object") return;
    const item = value as { type?: string; fields?: Record<string, unknown> };
    for (const arg of catalog.blocks.find(block => block.type === item.type)?.args ?? [])
      if (arg.kind === "module_address" && typeof item.fields?.[arg.name] === "string") used.add(String(item.fields[arg.name]));
    Object.values(value).forEach(visit);
  }
  visit(workspace); return used;
}
/** Convert old physical selectors once; the resulting project contains logical IDs only. */
export function migrateModuleResources<T extends Record<string, unknown>>(source: T): T {
  const workspace = structuredClone(source);
  const resources = [...resourcesOf(workspace)];
  const byAddress = new Map<string, ModuleResource>();
  function visit(value: unknown) {
    if (!value || typeof value !== "object") return;
    const item = value as { type?: string; fields?: Record<string, unknown> };
    for (const arg of catalog.blocks.find(block => block.type === item.type)?.args ?? []) {
      if (arg.kind !== "module_address") continue;
      const selected = String(item.fields?.[arg.name] ?? "");
      if (!/^[1-9]\d*$/.test(selected)) continue;
      const kind = normalizeKind(arg.moduleKind);
      const key = `${kind}-${selected}`;
      let resource = byAddress.get(key) ?? resources.find(resource => resource.id === key);
      if (!resource) {
        resource = { id: key, kind, name: `${MODULE_KINDS[kind]} ${resources.filter(item => item.kind === kind).length + 1}` };
        resources.push(resource); byAddress.set(key, resource);
      }
      if (arg.name === "LEFT") resource.name = "IR esquerdo";
      if (arg.name === "RIGHT") resource.name = "IR direito";
      item.fields![arg.name] = resource.id;
    }
    Object.values(value).forEach(visit);
  }
  visit(workspace);
  if (resources.length || (workspace as ModuleWorkspace).moduleResources) (workspace as ModuleWorkspace).moduleResources = { version: 1, key: (workspace as ModuleWorkspace).moduleResources?.key ?? crypto.randomUUID(), items: resources };
  return workspace;
}
export function inventoryFingerprint(modules: SerModule[]) {
  return JSON.stringify(modules.map(module => [module.address, [...module.capabilities].sort(), module.infrared_channels ?? (module.address === 1 || module.address === 2 ? 2 : 1)])
    .sort((a, b) => Number(a[0]) - Number(b[0])));
}
export function bindingIssues(resources: ModuleResource[], bindings: ModuleBindings, modules: SerModule[], used = new Set(resources.map(resource => resource.id))) {
  const issues: string[] = used.has("") ? ["Selecione um módulo do projeto nos blocos pendentes."] : [], occupied = new Map<string, string>();
  for (const resource of resources.filter(resource => used.has(resource.id))) {
    const binding = bindings[resource.id];
    if (!binding) { issues.push(`Associe “${resource.name}” a um módulo disponível.`); continue; }
    const module = modules.find(module => module.address === binding.address);
    if (!module?.capabilities.includes(resource.kind)) { issues.push(`Módulo associado a “${resource.name}” ausente ou incompatível.`); continue; }
    const channels = module.infrared_channels ?? (module.address === 1 || module.address === 2 ? 2 : 1);
    if (resource.kind === "infravermelho" && (!Number.isInteger(binding.channel) || binding.channel < 0 || binding.channel >= channels)) issues.push(`Canal inválido em “${resource.name}”.`);
    const key = `${binding.address}:${resource.kind}:${resource.kind === "infravermelho" ? binding.channel : 0}`;
    if (occupied.has(key)) issues.push(`“${resource.name}” e “${occupied.get(key)}” usam o mesmo módulo/canal.`);
    occupied.set(key, resource.name);
  }
  for (const id of used) if (id && !/^\d+$/.test(id) && !resources.some(resource => resource.id === id)) issues.push(`Recurso “${id}” não está cadastrado no projeto.`);
  return issues;
}
export function suggestBindings(resources: ModuleResource[], modules: SerModule[], previous: ModuleBindings = {}) {
  const bindings: ModuleBindings = {};
  for (const resource of resources) {
    const known = previous[resource.id];
    if (known && !bindingIssues([resource], { [resource.id]: known }, modules).length) bindings[resource.id] = known;
  }
  // Never guess sides when several identical devices/channels are available.
  for (const resource of resources) {
    if (bindings[resource.id]) continue;
    const candidates = modules.filter(module => module.capabilities.includes(resource.kind)).flatMap(module =>
      Array.from({ length: resource.kind === "infravermelho" ? module.infrared_channels ?? (module.address === 1 || module.address === 2 ? 2 : 1) : 1 }, (_, channel) => ({ address: module.address, channel })))
      .filter(candidate => !resources.some(other => other.kind === resource.kind && bindings[other.id]?.address === candidate.address && bindings[other.id]?.channel === candidate.channel));
    const remaining = resources.filter(other => other.kind === resource.kind && !bindings[other.id]);
    if (remaining.length === 1 && candidates.length === 1) bindings[resource.id] = candidates[0];
  }
  return bindings;
}
const profileKey = (project: string, device: string) => `spw:module-map:${project}:${device}`;
export function readBindings(project: string, device: string): ModuleBindings {
  try { return z.record(z.string(), z.object({ address: z.number().int().min(1).max(47), channel: z.number().int().min(0).max(1) })).parse(JSON.parse(localStorage.getItem(profileKey(project, device)) ?? "{}")); } catch { return {}; }
}
export function writeBindings(project: string, device: string, bindings: ModuleBindings) { localStorage.setItem(profileKey(project, device), JSON.stringify(bindings)); }

export const mappingKeyOf = (workspace: Record<string, unknown>) => (workspace as ModuleWorkspace).moduleResources?.key ?? "";
