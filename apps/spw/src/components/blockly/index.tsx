import { useState, useEffect, useLayoutEffect, useRef } from "react";
import * as Blockly from "blockly";

import { pythonGenerator } from "./generators";
import { registerBlockly } from "./workspace";
import { getCurrentBlocklyTheme } from "./theme";
import { toolbox } from "./toolbox";

import type { EditorDocument, WorkspaceJson } from "../../lib/project";
import { addPlayControl } from "./play-control";
import { catalog } from "./block-catalog";
import { isModuleAvailable, moduleAddressOptions } from "./module-options";

type BlocklyEditorProps = {
  document: EditorDocument;
  disabled: boolean;
  onCodeChange: (id: string, code: string, workspace: WorkspaceJson) => void;
  onPaletteWidthChange: (width: number) => void;
  onExecute: () => void;
  executeDisabled?: boolean;
  onReady?: (capture: (() => WorkspaceSnapshot | null) | null) => void;
};

export type WorkspaceSnapshot = Pick<EditorDocument, "id" | "workspace" | "code">;

export function BlocklyEditor(props: BlocklyEditorProps) {
  const [loadError, setLoadError] = useState(false);
  const hostRef = useRef<HTMLDivElement | null>(null);
  const workspaceRef = useRef<Blockly.WorkspaceSvg | null>(null);
  const callbacks = useRef(props);
  const loadedId = useRef<string | null>(null);
  useLayoutEffect(() => {
    callbacks.current = props;
  });

  useEffect(() => {
    if (!hostRef.current) return;
    registerBlockly();
    const workspace = Blockly.inject(hostRef.current, {
      renderer: "zelos",
      theme: getCurrentBlocklyTheme(),
      toolbox,
      plugins: {
        flyoutsVerticalToolbox: "ContinuousFlyout",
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
      capture();
      callbacks.current.onExecute();
    });
    const listener = (event: Blockly.Events.Abstract) => {
      if (!event.isUiEvent) capture();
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
    control?.setAttribute("aria-disabled", String(Boolean(props.executeDisabled)));
    control?.setAttribute("tabindex", props.executeDisabled ? "-1" : "0");
    if (control instanceof SVGElement) control.style.opacity = props.executeDisabled ? "0.35" : "1";
  }, [props.executeDisabled]);

  // Explicit load after mount and on document transition, independent of timers.
  useEffect(() => {
    const workspace = workspaceRef.current;
    if (!workspace || loadedId.current === props.document.id) return;
    Blockly.Events.disable();
    try {
      workspace.clear();
      Blockly.serialization.workspaces.load(props.document.workspace, workspace, {
        recordUndo: false,
      });
      workspace.clearUndo();
      loadedId.current = props.document.id;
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
    const code = pythonGenerator.workspaceToCode(workspace);
    callbacks.current.onCodeChange(props.document.id, code, props.document.workspace);
  }, [props.document.id, props.document.workspace]);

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
