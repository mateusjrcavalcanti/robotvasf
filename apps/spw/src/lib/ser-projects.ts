import { serProgram } from "../components/blockly/ser-program";
import { projectSchema, type RobotProject } from "./project";
import type { SerClient } from "./ser-client";

export type SerProjectSummary = { id: string; name: string; updatedAt: string; size: number };
export type SerFileEntry = { directory?: SerDirectory; name: string; kind: "directory" | "program" | "asset"; id?: string; sha256?: string; size?: number };
export type SerDirectory = "" | "programs" | "images" | "videos" | "audio";

const CHUNK = 4096;
const MAX_PROJECT = 1024 * 1024;

export async function listSerProjects(client: SerClient) {
  return (await client.command("project.list", {})).projects ?? [];
}

export async function listSerFiles(client: SerClient, directory: SerDirectory) {
  return (await client.command("file.list", { directory })).entries ?? [];
}

export async function saveSerProject(client: SerClient, project: RobotProject) {
  const parsed = projectSchema.parse(project);
  // Drafts remain saveable; valid workspaces also carry SER's validated IR.
  let executable: ReturnType<typeof serProgram> | undefined;
  try { executable = serProgram(parsed.workspace, parsed.visionMode); } catch { /* Incomplete draft. */ }
  const bytes = new TextEncoder().encode(JSON.stringify({ ...parsed, executable }));
  if (!bytes.length || bytes.length > MAX_PROJECT) throw Error("O programa excede 1 MiB.");
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const sha256 = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
  await client.command("project.begin", { id: parsed.id, sha256, size: bytes.length });
  for (let offset = 0; offset < bytes.length; offset += CHUNK) {
    const chunk = bytes.slice(offset, offset + CHUNK);
    const data = btoa(Array.from(chunk, byte => String.fromCharCode(byte)).join(""));
    const reply = await client.command("project.chunk", { offset, data });
    if (reply.offset !== offset + chunk.length) throw Error("Posição de transferência inválida.");
  }
  await client.command("project.commit", {});
  return parsed;
}

export async function readSerProject(client: SerClient, id: string) {
  const chunks: Uint8Array[] = [];
  let offset = 0;
  let total = -1;
  do {
    const reply = await client.command("project.read", { id, offset });
    if (typeof reply.total !== "number" || reply.total < 1 || reply.total > MAX_PROJECT ||
        typeof reply.data !== "string" || typeof reply.offset !== "number" || reply.offset <= offset ||
        (total >= 0 && total !== reply.total)) throw Error("Resposta de programa inválida.");
    const bytes = Uint8Array.from(atob(reply.data), character => character.charCodeAt(0));
    if (bytes.length !== reply.offset - offset) throw Error("Fragmento de programa inválido.");
    chunks.push(bytes);
    offset = reply.offset;
    total = reply.total;
  } while (offset < total);
  const content = new Uint8Array(total);
  let position = 0;
  for (const chunk of chunks) { content.set(chunk, position); position += chunk.length; }
  const project = projectSchema.parse(JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(content)));
  if (project.id !== id) throw Error("Identificador de programa divergente.");
  return project;
}

export async function listSerLibrary(client: SerClient): Promise<SerFileEntry[]> {
  const [projects, media] = await Promise.all([client.command("project.list", {}), client.command("asset.list", {})]);
  if (!Array.isArray(projects.projects) || !Array.isArray(media.assets)) throw Error("O SER não retornou uma lista de arquivos válida.");
  return [
    ...projects.projects.map(project => ({...project,kind:"program" as const,directory:"programs" as const})),
    ...media.assets.map(asset => ({...asset,kind:"asset" as const,directory:asset.kind as SerDirectory})),
  ].sort((a,b)=>a.name.localeCompare(b.name,"pt-BR"));
}
