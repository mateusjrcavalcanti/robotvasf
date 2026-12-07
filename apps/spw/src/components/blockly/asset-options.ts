import type { SerAsset } from "../../lib/ser-client";

let assets: SerAsset[] = [];
const remembered = new Map<SerAsset["kind"], Set<string>>([
  ["images", new Set()], ["videos", new Set()], ["audio", new Set()],
]);

export function setSerAssets(next: SerAsset[]) {
  assets = next;
  if (typeof window !== "undefined") window.dispatchEvent(new Event("robotvasf:assets"));
}

export function assetOptions(kind: SerAsset["kind"], selected?: string | null): [string, string][] {
  const options: [string, string][] = assets.filter(asset => asset.kind === kind)
    .map(asset => [asset.name, asset.name]);
  for (const name of [...(remembered.get(kind) ?? []), ...(selected ? [selected] : [])]) {
    if (!options.some(option => option[1] === name)) options.push([`${name} — indisponível`, name]);
  }
  return options.length ? options : [["Nenhum arquivo", ""]];
}

export function rememberAssetNames(workspace: Record<string, unknown>) {
  for (const names of remembered.values()) names.clear();
  function visit(value: unknown) {
    if (!value || typeof value !== "object") return;
    const item = value as Record<string, unknown>;
    const fields = item.fields as Record<string, unknown> | undefined;
    const name = fields?.FILE;
    if (typeof name === "string" && name) {
      const kind = item.type === "display_show_image" ? "images" :
        item.type === "display_play_video" ? "videos" : item.type === "native_speaker_play" ? "audio" : null;
      if (kind) remembered.get(kind)?.add(name);
    }
    Object.values(item).forEach(visit);
  }
  visit(workspace);
}
