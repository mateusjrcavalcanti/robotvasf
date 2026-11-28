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
  const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  circle.setAttribute("cx", "20");
  circle.setAttribute("cy", "20");
  circle.setAttribute("r", "19");
  const play = document.createElementNS("http://www.w3.org/2000/svg", "path");
  play.setAttribute("d", "M16 11.5v17l14-8.5z");
  svg.append(title, circle, play);
  workspace.getParentSvg().appendChild(svg);

  const stopPointer = (event: Event) => event.stopPropagation();
  const click = (event: MouseEvent) => {
    event.stopPropagation();
    onExecute();
  };
  const keydown = (event: KeyboardEvent) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onExecute();
    }
  };
  svg.addEventListener("pointerdown", stopPointer);
  svg.addEventListener("click", click);
  svg.addEventListener("keydown", keydown);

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
      const left = zoomBounds.left + (zoomBounds.getWidth() - 40) / 2;
      const top = zoomBounds.top - 52;
      svg.setAttribute("transform", `translate(${left}, ${top})`);
      bounds = new Blockly.utils.Rect(top, top + 40, left, left + 40);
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
    svg.remove();
  };
}
