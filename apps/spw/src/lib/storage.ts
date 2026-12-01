import { z } from "zod";
import { newDocument, type EditorDocument } from "./project";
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
  assets: z.array(projectAssetSchema).max(32).default([]),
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
  // Compatible with the previous v1 draft; baseline always comes from IndexedDB.
  localStorage.setItem(
    DRAFT_KEY,
    JSON.stringify({
      schemaVersion: 1,
      ...(document.saved ? { id: document.saved.id } : {}),
      name: document.name,
      workspace: document.workspace,
      generatedPython: document.code,
      assets: document.assets ?? [],
    }),
  );
}

export function restoreDocument(draft: LocalDraft, projects: RobotProject[]): EditorDocument {
  const saved = projects.find((project) => project.id === draft.id) ?? null;
  return {
    ...newDocument(),
    name: draft.name,
    workspace: draft.workspace,
    code: draft.generatedPython,
    saved,
    assets: draft.assets ?? saved?.assets ?? [],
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
