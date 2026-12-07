import * as Blockly from "blockly";

/** Adds Play to Blockly's own SVG control layer and positioning lifecycle. */
export function addPlayControl(workspace: Blockly.WorkspaceSvg, onExecute: () => void) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "g");
  svg.classList.add("blocklyPlayControl");
  svg.setAttribute("role", "button");
  svg.setAttribute("tabindex", "0");
  svg.setAttribute("aria-label", "Executar");

  const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
  title.textContent = "Executar";
  const background = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  background.setAttribute("cx", "33"); background.setAttribute("cy", "33"); background.setAttribute("r", "32");
  const play = document.createElementNS("http://www.w3.org/2000/svg", "path");
  play.setAttribute("d", "M27 22v22l17-11z");
  svg.append(title, background, play);
  workspace.getParentSvg().appendChild(svg);

  const stopPointer = (event: Event) => event.stopPropagation();
  const click = (event: MouseEvent) => {
    event.stopPropagation();
    if (svg.getAttribute("aria-disabled") !== "true") onExecute();
  };
  const keydown = (event: KeyboardEvent) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (svg.getAttribute("aria-disabled") !== "true") onExecute();
    }
  };
  svg.addEventListener("pointerdown", stopPointer);
  svg.addEventListener("click", click);
  svg.addEventListener("keydown", keydown);

  let tooltip: HTMLDivElement | null = null;
  const hideTooltip = () => { tooltip?.remove(); tooltip = null; svg.removeAttribute("aria-describedby"); };
  const showTooltip = () => {
    hideTooltip();
    tooltip = document.createElement("div");
    tooltip.id = `spw-execute-help-${Blockly.utils.idGenerator.getNextUniqueId()}`;
    tooltip.setAttribute("role", "tooltip");
    tooltip.className = "spw-execute-tooltip";
    tooltip.textContent = svg.getAttribute("aria-label") ?? "Executar";
    const rect = svg.getBoundingClientRect();
    tooltip.style.left = `${Math.max(8, Math.min(rect.left + rect.width / 2 - 150, window.innerWidth - 308))}px`;
    tooltip.style.top = `${Math.max(72, rect.top - 10)}px`;
    document.body.appendChild(tooltip);
    svg.setAttribute("aria-describedby", tooltip.id);
  };
  svg.addEventListener("mouseenter", showTooltip);
  svg.addEventListener("mouseleave", hideTooltip);
  svg.addEventListener("focus", showTooltip);
  svg.addEventListener("blur", hideTooltip);

  let bounds: Blockly.utils.Rect | null = null;
  const control: Blockly.IPositionable = {
    id: "spw-play-control",
    position(_metrics, savedPositions) {
      const zoom = workspace
        .getComponentManager()
        .getComponents(Blockly.ComponentManager.Capability.POSITIONABLE, true)
        .find((component) => component instanceof Blockly.ZoomControls);
      const zoomBounds = zoom?.getBoundingRectangle();
      if (!zoomBounds) return;
      const left = zoomBounds.left - 78;
      const top = zoomBounds.bottom - 66;
      svg.setAttribute("transform", `translate(${left}, ${top})`);
      bounds = new Blockly.utils.Rect(top, top + 66, left, left + 66);
      savedPositions.push(bounds);
    },
    getBoundingRectangle() {
      return bounds;
    },
  };
  workspace.getComponentManager().addComponent({
    component: control,
    capabilities: [Blockly.ComponentManager.Capability.POSITIONABLE],
    weight: Blockly.ComponentManager.ComponentWeight.ZOOM_CONTROLS_WEIGHT + 1,
  });
  Blockly.svgResize(workspace);

  return () => {
    workspace.getComponentManager().removeComponent(control.id);
    svg.removeEventListener("pointerdown", stopPointer);
    svg.removeEventListener("click", click);
    svg.removeEventListener("keydown", keydown);
    svg.removeEventListener("mouseenter", showTooltip);
    svg.removeEventListener("mouseleave", hideTooltip);
    svg.removeEventListener("focus", showTooltip);
    svg.removeEventListener("blur", hideTooltip);
    hideTooltip();
    svg.remove();
  };
}


export function setPlayControlState(control: Element, running: boolean, disabled: boolean, reason?: string) {
  const label = running ? "Parar execução" : disabled && reason ? reason : "Executar";
  control.setAttribute("aria-disabled", String(disabled));
  control.setAttribute("aria-pressed", String(running));
  control.setAttribute("tabindex", "0");
  control.setAttribute("aria-label", label);
  const tooltipId = control.getAttribute("aria-describedby");
  if (tooltipId) { const tooltip = document.getElementById(tooltipId); if (tooltip) tooltip.textContent = label; }
  control.classList.toggle("is-running", running);
  const title=control.querySelector("title"); if(title) title.textContent=label;
  control.querySelector("path")?.setAttribute("d",running ? "M24 24h18v18H24z" : "M27 22v22l17-11z");
  if(control instanceof SVGElement) control.style.opacity=disabled ? "0.35" : "1";
}
