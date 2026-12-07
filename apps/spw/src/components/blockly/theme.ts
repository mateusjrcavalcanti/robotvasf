import * as Blockly from "blockly/core";

/** Blockly expects resolved colors for styles it processes as RGB values. */
export function getCurrentBlocklyTheme() {
  const css = getComputedStyle(document.documentElement);
  const color = (name: string) => css.getPropertyValue(name).trim();
  const light = document.documentElement.dataset.theme === "light";
  return Blockly.Theme.defineTheme(light ? "spw-light" : "spw-dracula", {
    name: light ? "spw-light" : "spw-dracula",
    base: Blockly.Themes.Classic,
    blockStyles: {
      math_blocks: { colourPrimary: "#4C9A40" },
      logic_blocks: { colourPrimary: "#4C9A40" },
      text_blocks: { colourPrimary: "#4C9A40" },
      variable_blocks: { colourPrimary: "#FF5722" },
      variable_dynamic_blocks: { colourPrimary: "#FF5722" },
      procedure_blocks: { colourPrimary: "#F44336" },
      loop_blocks: { colourPrimary: "#E58026" },
      list_blocks: { colourPrimary: "#5574CB" },
      colour_blocks: { colourPrimary: "#FF79C6" },
      hat_blocks: { colourPrimary: "#FFC107", hat: "cap" },
    },
    fontStyle: {
      family: "Lato, system-ui, sans-serif",
      weight: "normal",
      size: 14,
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
