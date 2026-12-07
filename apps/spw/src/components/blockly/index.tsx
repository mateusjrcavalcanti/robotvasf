import { activateResources } from "./resource-workspace";
import { resourcesOf } from "../../lib/project-modules";
import { useState, useEffect, useLayoutEffect, useRef } from "react";
import * as Blockly from "blockly";

import { pythonGenerator } from "./generators";
import { registerBlockly } from "./workspace";
import { getCurrentBlocklyTheme } from "./theme";
import { buildToolbox } from "./toolbox";

import type { EditorDocument, WorkspaceJson } from "../../lib/project";
import { visionBlockWarning, type VisionMode } from "../../lib/vision";
import { addPlayControl, setPlayControlState } from "./play-control";
import { catalog } from "./block-catalog";
import { isModuleAvailable, moduleAddressOptions } from "./module-options";
import { assetOptions, rememberAssetNames } from "./asset-options";
import { migrateMediaWorkspace } from "./migrate-media-workspace";

type BlocklyEditorProps = {
  document: EditorDocument;
  disabled: boolean;
  onCodeChange: (id: string, code: string, workspace: WorkspaceJson) => void;
  onPaletteWidthChange: (width: number) => void;
  onExecute: () => void;
  onStop: () => void;
  executing: boolean;
  executeDisabled?: boolean;
  executeDisabledReason?: string;
  onReady?: (capture: (() => WorkspaceSnapshot | null) | null) => void;
};

export type WorkspaceSnapshot = Pick<EditorDocument, "id" | "workspace" | "code">;

export function BlocklyEditor(props: BlocklyEditorProps) {
  const [loadError, setLoadError] = useState(false);
  const hostRef = useRef<HTMLDivElement | null>(null);
  const workspaceRef = useRef<Blockly.WorkspaceSvg | null>(null);
  const callbacks = useRef(props);
  const loadedId = useRef<string | null>(null);
  const loadedResources = useRef("");
  const appliedVisionMode = useRef<VisionMode>(props.document.visionMode);
  useLayoutEffect(() => {
    callbacks.current = props;
  });

  const refreshVisionWarnings = (workspace: Blockly.WorkspaceSvg, mode: VisionMode) => {
    Blockly.Events.disable();
    try {
      for (const block of workspace.getAllBlocks(false)) {
        block.setWarningText(visionBlockWarning(block.type, mode), "ser-vision");
      }
    } finally {
      Blockly.Events.enable();
    }
  };

  useEffect(() => {
    if (!hostRef.current) return;
    registerBlockly();
    activateResources(resourcesOf(callbacks.current.document.workspace));
    const initialMode = callbacks.current.document.visionMode;
    appliedVisionMode.current = initialMode;
    const workspace = Blockly.inject(hostRef.current, {
      renderer: "zelos",
      theme: getCurrentBlocklyTheme(),
      toolbox: buildToolbox(initialMode),
      plugins: {
        flyoutsVerticalToolbox: "SpwPaletteFlyout",
        metricsManager: "ContinuousMetrics",
        toolbox: "ContinuousToolbox",
      },
      grid: { spacing: 20, length: 3, colour: "var(--blockly-grid)", snap: true },
      zoom: {
        controls: true,
        wheel: true,
        startScale: 0.85,
        maxScale: 3,
        minScale: 0.3,
        scaleSpeed: 1.2,
      },
      move: { drag: true, wheel: true, scrollbars: { horizontal: true, vertical: true } },
      scrollbars: true,
      trashcan: false,
      sounds: true,
    });

    workspaceRef.current = workspace;
    const capture = (): WorkspaceSnapshot | null => {
      if (!loadedId.current) return null;
      const code = pythonGenerator.workspaceToCode(workspace);
      const json = Blockly.serialization.workspaces.save(workspace) as WorkspaceJson;
      callbacks.current.onCodeChange(loadedId.current, code, json);
      return { id: loadedId.current, code, workspace: json };
    };
    callbacks.current.onReady?.(capture);
    const disposePlayControl = addPlayControl(workspace, () => {
      if (callbacks.current.executeDisabled) return;
      if (callbacks.current.executing) callbacks.current.onStop();
      else { capture(); callbacks.current.onExecute(); }
    });
    const listener = (event: Blockly.Events.Abstract) => {
      if (!event.isUiEvent) {
        if (event.type === Blockly.Events.BLOCK_CREATE) {
          refreshVisionWarnings(workspace, callbacks.current.document.visionMode);
        }
        capture();
      }
    };
    workspace.addChangeListener(listener);
    const refreshModules = () => {
      Blockly.Events.disable();
      try {
        for (const block of workspace.getAllBlocks(false)) {
          const definition = catalog.blocks.find(item => item.type === block.type);
          for (const argument of definition?.args ?? []) {
            if (argument.kind !== "module_address") continue;
            const field = block.getField(argument.name);
            if (!(field instanceof Blockly.FieldDropdown)) continue;
            const selected = field.getValue();
            if (selected && !/^\d+$/.test(selected)) { field.getOptions(false); continue; }
            let restoring = true;
            field.setOptions(() => moduleAddressOptions(argument.moduleKind, restoring ? selected : field.getValue()));
            field.setValue(selected);
            restoring = false;
            block.setWarningText(selected && !isModuleAvailable(selected, argument.moduleKind) ? `Módulo ${selected} indisponível para este recurso` : null, "ser-module");
          }
        }
      } finally {
        Blockly.Events.enable();
      }
    };
    window.addEventListener("robotvasf:modules", refreshModules);
    const refreshAssets = () => {
      Blockly.Events.disable();
      try {
        for (const block of workspace.getAllBlocks(false)) {
          const definition = catalog.blocks.find(item => item.type === block.type);
          for (const argument of definition?.args ?? []) {
            if (argument.kind !== "asset_file") continue;
            const field = block.getField(argument.name);
            if (!(field instanceof Blockly.FieldDropdown)) continue;
            const selected = field.getValue();
            let restoring = true;
            field.setOptions(function(this: Blockly.FieldDropdown) {
              return assetOptions(argument.assetKind, restoring ? selected : this.getValue());
            });
            field.setValue(selected);
            restoring = false;
          }
        }
      } finally { Blockly.Events.enable(); }
    };
    window.addEventListener("robotvasf:assets", refreshAssets);

    const reportPaletteWidth = () => {
      const flyout = workspace.getFlyout();
      const toolboxWidth = workspace.getToolbox()?.getWidth() ?? 0;
      callbacks.current.onPaletteWidthChange(
        toolboxWidth + (flyout?.isVisible() ? flyout.getWidth() : 0),
      );
    };

    const resizeObserver = new ResizeObserver(() => {
      if (workspaceRef.current) {
        Blockly.svgResize(workspaceRef.current);
        reportPaletteWidth();
      }
    });
    resizeObserver.observe(hostRef.current);
    const toolboxElement = hostRef.current.querySelector(".blocklyToolboxDiv");
    if (toolboxElement) resizeObserver.observe(toolboxElement);
    const flyoutElement = hostRef.current.querySelector(".blocklyFlyout");
    const flyoutObserver = new MutationObserver(reportPaletteWidth);
    if (flyoutElement) {
      resizeObserver.observe(flyoutElement);
      flyoutObserver.observe(flyoutElement, {
        attributes: true,
        attributeFilter: ["style", "display"],
      });
    }
    reportPaletteWidth();

    const themeObserver = new MutationObserver(() => {
      workspace.setTheme(getCurrentBlocklyTheme());
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });

    return () => {
      callbacks.current.onReady?.(null);
      disposePlayControl();
      window.removeEventListener("robotvasf:modules", refreshModules);
      window.removeEventListener("robotvasf:assets", refreshAssets);
      resizeObserver.disconnect();
      flyoutObserver.disconnect();
      themeObserver.disconnect();
      workspace.removeChangeListener(listener);
      workspace.dispose();
      workspaceRef.current = null;
      loadedId.current = null;
    };
  }, []);

  useEffect(() => {
    const control = hostRef.current?.querySelector(".blocklyPlayControl");
    if (control) setPlayControlState(control, props.executing, Boolean(props.executeDisabled), props.executeDisabledReason);
  }, [props.executing, props.executeDisabled, props.executeDisabledReason]);

  // Explicit load after mount and on document transition, independent of timers.
  useEffect(() => {
    const workspace = workspaceRef.current;
    const resources = resourcesOf(props.document.workspace);
    const resourceKey = JSON.stringify(resources);
    if (!workspace || (loadedId.current === props.document.id && loadedResources.current === resourceKey)) return;
    activateResources(resources);
    Blockly.Events.disable();
    try {
      workspace.clear();
      const migrated = migrateMediaWorkspace(props.document.workspace);
      migrated.moduleResources ??= { version: 1, key: crypto.randomUUID(), items: [] };
      rememberAssetNames(migrated);
      Blockly.serialization.workspaces.load(migrated, workspace, {
        recordUndo: false,
      });
      workspace.clearUndo();
      loadedId.current = props.document.id;
      loadedResources.current = resourceKey;
      workspace.updateToolbox(buildToolbox(props.document.visionMode));
      workspace.scrollCenter();
    } catch {
      loadedId.current = null;
      // Leave the document data untouched; report load failure to the UI.
      setLoadError(true);
      return;
    } finally {
      Blockly.Events.enable();
    }
    setLoadError(false);
    refreshVisionWarnings(workspace, props.document.visionMode);
    const code = pythonGenerator.workspaceToCode(workspace);
    callbacks.current.onCodeChange(props.document.id, code, props.document.workspace);
  }, [props.document.id, props.document.workspace]);

  useEffect(() => {
    const workspace = workspaceRef.current;
    if (!workspace) return;
    const mode = props.document.visionMode;
    if (appliedVisionMode.current !== mode) {
      workspace.updateToolbox(buildToolbox(mode));
      appliedVisionMode.current = mode;
    }
    refreshVisionWarnings(workspace, mode);
  }, [props.document.visionMode]);

  return (
    <>
      {loadError && (
        <p role="alert" className="absolute z-10 bg-card p-3 text-sm text-destructive">
          Não foi possível carregar os blocos. O documento foi preservado.
        </p>
      )}
      <div
        ref={hostRef}
        className="h-full min-w-0 w-full overflow-hidden"
        inert={props.disabled || loadError}
        aria-label="Espaco de trabalho Blockly"
      />
    </>
  );
}
