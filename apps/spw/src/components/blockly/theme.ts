import * as Blockly from "blockly/core";

/** Blockly expects resolved colors for styles it processes as RGB values. */
export function getCurrentBlocklyTheme() {
  const css = getComputedStyle(document.documentElement);
  const color = (name: string) => css.getPropertyValue(name).trim();
  const light = document.documentElement.dataset.theme === "light";
  return Blockly.Theme.defineTheme(light ? "spw-light" : "spw-dracula", {
    name: light ? "spw-light" : "spw-dracula",
    base: Blockly.Themes.Classic,
    fontStyle: {
      family: "var(--font-sour-gummy), Inter, system-ui, sans-serif",
      weight: "normal",
      size: 12,
    },
    componentStyles: {
      workspaceBackgroundColour: color("--blockly-workspace"),
      toolboxBackgroundColour: color("--blockly-toolbox"),
      toolboxForegroundColour: color("--blockly-toolbox-foreground"),
      flyoutBackgroundColour: color("--blockly-flyout"),
      flyoutForegroundColour: color("--blockly-toolbox-foreground"),
      flyoutOpacity: light ? 0.98 : 0.96,
      scrollbarColour: color("--blockly-scrollbar"),
      insertionMarkerColour: color("--blockly-insertion"),
      insertionMarkerOpacity: 0.35,
      scrollbarOpacity: 0.45,
      cursorColour: color("--blockly-cursor"),
    },
  });
}
