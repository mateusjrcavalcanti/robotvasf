import { z } from "zod";

export const projectAssetSchema = z.object({ name: z.string().min(1).max(96),
  sha256: z.string().regex(/^[0-9a-f]{64}$/), size: z.number().int().positive().max(32 * 1024 * 1024) });

export const projectSchema = z.object({
  schemaVersion: z.literal(1),
  id: z.uuid(),
  name: z.string().min(1),
  createdAt: z.iso.datetime(),
  updatedAt: z.iso.datetime(),
  workspace: z.record(z.string(), z.unknown()),
  generatedPython: z.string(),
  targetRuntimeVersion: z.string().default("0.1.0"),
  notes: z.string().default(""),
  assets: z.array(projectAssetSchema).max(32).default([]),
});

export type RobotProject = z.infer<typeof projectSchema>;

export function createProject(
  name: string,
  workspace: object,
  generatedPython: string,
): RobotProject {
  const now = new Date().toISOString();

  return {
    schemaVersion: 1,
    id: crypto.randomUUID(),
    name,
    createdAt: now,
    updatedAt: now,
    workspace: workspace as Record<string, unknown>,
    generatedPython,
    targetRuntimeVersion: "0.1.0",
    notes: "",
    assets: [],
  };
}

export type WorkspaceJson = Record<string, unknown>;
export type EditorDocument = {
  id: string;
  name: string;
  workspace: WorkspaceJson;
  code: string;
  saved: RobotProject | null;
  assets?: z.infer<typeof projectAssetSchema>[];
};

export function newDocument(project?: RobotProject): EditorDocument {
  return {
    id: crypto.randomUUID(),
    name: project?.name ?? "",
    workspace: project?.workspace ?? {},
    code: project?.generatedPython ?? "",
    saved: project ?? null,
    assets: project?.assets ?? [],
  };
}

export function isDocumentDirty(document: EditorDocument) {
  return (
    document.name.trim() !== (document.saved?.name ?? "") ||
    JSON.stringify(document.workspace) !== JSON.stringify(document.saved?.workspace ?? {}) ||
    JSON.stringify(document.assets ?? []) !== JSON.stringify(document.saved?.assets ?? [])
  );
}

export function projectFromDocument(document: EditorDocument, name = document.name): RobotProject {
  if (!name.trim()) throw new Error("Informe o nome do projeto.");
  return document.saved
    ? {
        ...document.saved,
        name: name.trim(),
        workspace: document.workspace,
        generatedPython: document.code,
        assets: document.assets ?? [],
        updatedAt: new Date().toISOString(),
      }
    : { ...createProject(name.trim(), document.workspace, document.code), assets: document.assets ?? [] };
}
