import { z } from "zod";
import visionCatalog from "../../../../shared/vision/catalog.json";
import { catalog } from "../components/blockly/block-catalog";

export const VISION_MODE_IDS = ["conventional", "objects", "poses", "classification", "segmentation"] as const;
export type VisionMode = (typeof VISION_MODE_IDS)[number];
export const visionModeSchema = z.enum(VISION_MODE_IDS);

export type VisionModeInfo = {
  id: VisionMode;
  name: string;
  capability: string | null;
  model: { file: string; name: string; license: string; inputSize: number[] } | null;
};

export const VISION_MODES = visionCatalog.modes as VisionModeInfo[];

export const COCO_DROPDOWN_OPTIONS: [string, string][] = [
  ["qualquer objeto", "qualquer"],
  ...visionCatalog.cocoClasses.map((item): [string, string] => [item.pt, item.en]),
];
export const VOC_DROPDOWN_OPTIONS: [string, string][] = visionCatalog.vocClasses
  .filter(item => item.id !== 0).map(item => [item.pt, String(item.id)]);
export const KEYPOINT_DROPDOWN_OPTIONS: [string, string][] = visionCatalog.cocoKeypoints
  .map(item => [item.pt, String(item.id)]);

export const SELECTION_DROPDOWN_OPTIONS: [string, string][] = visionCatalog.selectionModes.map(
  (item): [string, string] => [item.pt, item.id],
);

export type SerVisionCapabilities = {
  available: boolean;
  active_mode: string | null;
  loading: boolean;
  camera_fps?: number;
  inference_fps?: number;
  frame_id?: number;
  result_age_ms?: number | null;
  installed_modes: string[];
  implemented_modes?: string[];
  ready_modes?: string[];
  mode_status?: Record<string, { installed: boolean; implemented: boolean; ready: boolean; reason?: string | null }>;
  models_dir?: string | null;
  error?: string | null;
};

const CAPABILITY_TO_MODE: Record<string, VisionMode> = {};
for (const mode of VISION_MODES) {
  if (mode.capability) CAPABILITY_TO_MODE[mode.capability] = mode.id;
}

const MODE_LABELS: Record<VisionMode, string> = Object.fromEntries(
  VISION_MODES.map((mode) => [mode.id, mode.name]),
) as Record<VisionMode, string>;

export function visionModeLabel(mode: VisionMode): string {
  return MODE_LABELS[mode] ?? mode;
}

export function blockVisionCapability(type: string): string | null {
  return catalog.blocks.find((block) => block.type === type)?.visionCapability ?? null;
}

export function requiredModeForCapability(capability: string | null): VisionMode | null {
  if (!capability || capability === "vision.conventional") return null;
  return CAPABILITY_TO_MODE[capability] ?? null;
}

export function isVisionBlockCompatible(type: string, selectedMode: VisionMode): boolean {
  const capability = blockVisionCapability(type);
  const required = requiredModeForCapability(capability);
  return required === null || required === selectedMode;
}

export function visionBlockWarning(type: string, selectedMode: VisionMode): string | null {
  const required = requiredModeForCapability(blockVisionCapability(type));
  if (!required || required === selectedMode) return null;
  return `Este bloco requer o modo "${visionModeLabel(required)}" (modo atual: "${visionModeLabel(selectedMode)}").`;
}

export type WorkspaceVisionAnalysis = {
  usesVision: boolean;
  requiredModes: VisionMode[];
  incompatibleTypes: string[];
  suggestedMode: VisionMode | null;
};

export function analyzeWorkspaceVision(
  workspace: Record<string, unknown>,
  selectedMode: VisionMode,
): WorkspaceVisionAnalysis {
  const usedCapabilities = new Set<string>();
  const requiredModes = new Set<VisionMode>();
  const incompatibleTypes = new Set<string>();

  function walk(node: unknown) {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) {
      node.forEach(walk);
      return;
    }
    const record = node as Record<string, unknown>;
    if (typeof record.type === "string") {
      const capability = blockVisionCapability(record.type);
      if (capability) {
        usedCapabilities.add(capability);
        const required = requiredModeForCapability(capability);
        if (required) {
          requiredModes.add(required);
          if (required !== selectedMode) {
            incompatibleTypes.add(record.type);
          }
        }
      }
    }
    Object.values(record).forEach(walk);
  }

  walk(workspace);
  const modes = [...requiredModes];
  return {
    usesVision: usedCapabilities.size > 0,
    requiredModes: modes,
    incompatibleTypes: [...incompatibleTypes],
    suggestedMode: modes.length === 1 && modes[0] !== selectedMode ? modes[0] : null,
  };
}

export function inferInitialVisionMode(workspace: Record<string, unknown>): VisionMode {
  const analysis = analyzeWorkspaceVision(workspace, "objects");
  return analysis.requiredModes.length === 1 ? analysis.requiredModes[0] : "objects";
}

export function visionModeChangeReason(workspace: Record<string, unknown>, target: VisionMode): string | undefined {
  const incompatible = analyzeWorkspaceVision(workspace, target).incompatibleTypes;
  if (!incompatible.length) return undefined;
  const blockers = incompatible.map(type => {
    const definition = catalog.blocks.find(item => item.type === type);
    const label = (definition?.message0 ?? type).replace(/%\d+/g, "").replace(/\s+/g, " ").trim();
    const required = requiredModeForCapability(blockVisionCapability(type));
    return `“${label}”${required ? ` requer ${visionModeLabel(required)}` : ""}`;
  });
  return `Não é possível usar ${visionModeLabel(target)}: ${blockers.join("; ")}. Remova ou substitua esses blocos antes de alterar o modo.`;
}
