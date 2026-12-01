import { openDB } from "idb";
import type { SerClient } from "./ser-client";

export type ProjectAsset = { name: string; sha256: string; size: number };
const MAX_FILE = 32 * 1024 * 1024;
export const MAX_PROJECT_MEDIA = 64 * 1024 * 1024;
async function database() {
  return openDB("robotvasf-spw-media", 1, { upgrade(db) { db.createObjectStore("files"); } });
}
export async function importSerAsset(file: File): Promise<ProjectAsset> {
  if (!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/.test(file.name) || !/\.(png|jpe?g|mp4|wav)$/i.test(file.name))
    throw Error("Use PNG, JPEG, MP4 ou WAV e nomes sem espaços, acentos ou barras.");
  if (!file.size || file.size > MAX_FILE) throw Error("Cada arquivo pode ter até 32 MiB.");
  const content = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", content);
  const sha256 = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
  await (await database()).put("files", new Blob([content], { type: file.type }), sha256);
  return { name: file.name, sha256, size: file.size };
}
export async function sendSerAssets(client: SerClient, assets: ProjectAsset[], progress: (text: string) => void, signal?: AbortSignal) {
  // O SER mantém os arquivos do programa enviado por último; evita acumular
  // mídia de projetos anteriores até esgotar o armazenamento embarcado.
  await client.command("asset.clear", {});
  for (const asset of assets) {
    signal?.throwIfAborted();
    const blob = await (await database()).get("files", asset.sha256) as Blob | undefined;
    if (!blob || blob.size !== asset.size) throw Error(`Selecione novamente o arquivo ${asset.name}.`);
    const ready = await client.command("asset.begin", asset);
    if (ready.complete) continue;
    for (let offset = 0; offset < blob.size; offset += 4096) {
      signal?.throwIfAborted();
      const chunk = new Uint8Array(await blob.slice(offset, offset + 4096).arrayBuffer());
      const data = btoa(Array.from(chunk, byte => String.fromCharCode(byte)).join(""));
      const reply = await client.command("asset.chunk", { offset, data });
      if (reply.offset !== offset + chunk.length) throw Error("SER confirmou uma posição de arquivo inválida.");
      progress(`Enviando ${asset.name}: ${Math.round((offset + chunk.length) * 100 / blob.size)}%`);
    }
    await client.command("asset.commit", {});
  }
  signal?.throwIfAborted();
}
