import { migrateModuleResources } from "./project-modules";
import { z } from "zod";
import { newDocument, resolvedProjectVisionMode, type EditorDocument } from "./project";
import { inferInitialVisionMode, visionModeSchema } from "./vision";
import { type DBSchema, openDB } from "idb";

import { projectSchema, projectAssetSchema, type RobotProject } from "./project";

const DB_NAME = "spw-projects";
const STORE_NAME = "projects";

type SpwProjectsDb = DBSchema & {
  projects: {
    key: string;
    value: RobotProject;
  };
};

async function db() {
  return openDB<SpwProjectsDb>(DB_NAME, 1, {
    upgrade(database) {
      if (!database.objectStoreNames.contains(STORE_NAME)) {
        database.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    },
  });
}

export async function listLocalProjects() {
  const database = await db();
  const projects = await database.getAll(STORE_NAME);
  return projects.map((project) => projectSchema.parse(project));
}

export async function saveLocalProject(project: RobotProject) {
  const database = await db();
  const parsed = projectSchema.parse(project);
  await database.put(STORE_NAME, parsed);
  return parsed;
}

export async function ensureLocalProject(id: string, create: () => RobotProject) {
  const database = await db();
  const transaction = database.transaction(STORE_NAME, "readwrite");
  if (!(await transaction.store.getKey(id))) {
    const project = projectSchema.parse({ ...create(), id });
    await transaction.store.add(project);
  }
  await transaction.done;
}

export async function deleteLocalProject(projectId: string) {
  const database = await db();
  await database.delete(STORE_NAME, projectId);
}

const DRAFT_KEY = "spw-local-draft";
const THEME_KEY = "spw-theme";
const draftSchema = z.object({
  schemaVersion: z.literal(1).optional(),
  id: z.uuid().optional(),
  name: z.string(),
  workspace: z.record(z.string(), z.unknown()),
  generatedPython: z.string().default(""),
  origin: z.enum(["local", "device"]).optional(),
  remoteSaved: projectSchema.optional(),
  assets: z.array(projectAssetSchema).max(32).default([]),
  visionMode: visionModeSchema.optional(),
});
export type LocalDraft = z.infer<typeof draftSchema>;
export type Theme = "dark" | "light";

export function readLocalDraft(): LocalDraft | null {
  const stored = localStorage.getItem(DRAFT_KEY);
  if (!stored) return null;
  const parsed: unknown = JSON.parse(stored);
  return draftSchema.parse(parsed);
}

export function writeLocalDraft(document: EditorDocument) {
  localStorage.setItem(DRAFT_KEY, JSON.stringify(draftFromDocument(document)));
}

const SESSION_KEY = "spw-editor-session";
const sessionSchema = z.object({
  schemaVersion: z.literal(1),
  selectedId: z.uuid(),
  documents: z.array(z.object({ tabId: z.uuid(), draft: draftSchema })).min(1),
}).refine(session => new Set(session.documents.map(item => item.tabId)).size === session.documents.length &&
  session.documents.some(item => item.tabId === session.selectedId), "Sessão de abas inválida");
export type LocalEditorSession = z.infer<typeof sessionSchema>;

export function readLocalSession(): LocalEditorSession | null {
  const stored = localStorage.getItem(SESSION_KEY);
  return stored ? sessionSchema.parse(JSON.parse(stored)) : null;
}

export function writeLocalSession(documents: EditorDocument[], selectedId: string) {
  const session = sessionSchema.parse({
    schemaVersion: 1, selectedId,
    documents: documents.map(document => ({ tabId: document.id, draft: draftFromDocument(document) })),
  });
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

function draftFromDocument(document: EditorDocument): LocalDraft {
  return {
    schemaVersion: 1, origin: document.origin ?? "local",
    ...(document.origin === "device" && document.saved ? { remoteSaved: document.saved } : {}),
    ...(document.saved ? { id: document.saved.id } : {}),
    name: document.name, workspace: document.workspace, generatedPython: document.code,
    assets: document.assets ?? [], visionMode: document.visionMode,
  };
}

export function restoreDocument(draft: LocalDraft, projects: RobotProject[]): EditorDocument {
  const saved = draft.origin === "device" ? draft.remoteSaved ?? null : projects.find((project) => project.id === draft.id) ?? null;
  return {
    ...newDocument(),
    name: draft.name,
    workspace: migrateModuleResources(draft.workspace),
    code: draft.generatedPython,
    saved,
    origin: draft.origin ?? "local",
    assets: draft.assets ?? saved?.assets ?? [],
    visionMode: draft.visionMode ?? (saved ? resolvedProjectVisionMode(saved) : inferInitialVisionMode(draft.workspace)),
  };
}

export function readStoredTheme(): Theme {
  try {
    return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}
export function writeStoredTheme(theme: Theme) {
  localStorage.setItem(THEME_KEY, theme);
}

const LAST_SER_KEY = "spw-last-ser-device";
const lastSerSchema = z.object({ id: z.string().min(1), name: z.string() });
export type LastSerDevice = z.infer<typeof lastSerSchema>;
export function readLastSerDevice(): LastSerDevice | null {
  try {
    const value = localStorage.getItem(LAST_SER_KEY);
    return value ? lastSerSchema.parse(JSON.parse(value)) : null;
  } catch { return null; }
}
export function writeLastSerDevice(device: LastSerDevice) {
  try { localStorage.setItem(LAST_SER_KEY, JSON.stringify(lastSerSchema.parse(device))); } catch { /* History must not prevent a connection. */ }
}

// Tab-scoped intent: survive reload without reconnecting unrelated SPW tabs.
const SER_RESUME_KEY = "spw-ser-resume";
export function readSerResume(): LastSerDevice | null {
  try {
    const value = sessionStorage.getItem(SER_RESUME_KEY);
    return value ? lastSerSchema.parse(JSON.parse(value)) : null;
  } catch { return null; }
}
export function writeSerResume(device: LastSerDevice | null) {
  try {
    if (device) sessionStorage.setItem(SER_RESUME_KEY, JSON.stringify(lastSerSchema.parse(device)));
    else sessionStorage.removeItem(SER_RESUME_KEY);
  } catch { /* A blocked session store must not break the connection. */ }
}
