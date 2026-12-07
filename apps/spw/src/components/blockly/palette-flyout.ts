import * as Blockly from "blockly/core";
import { ContinuousFlyout } from "@blockly/continuous-toolbox";

export const PALETTE_MAX_WIDTH = 420;
export const PALETTE_SCALE = 0.85;
let nextClipId = 0;
const svgElement = <K extends keyof SVGElementTagNameMap>(tag: K) =>
  document.createElementNS("http://www.w3.org/2000/svg", tag);

/** A bounded palette whose hovered block remains the real, draggable block. */
export class PaletteFlyout extends ContinuousFlyout {
  private viewportClip?: SVGRectElement;
  private hoverClip?: SVGRectElement;
  private preview?: Blockly.BlockSvg;
  private closeTimer?: ReturnType<typeof setTimeout>;

  override getFlyoutScale() { return PALETTE_SCALE; }

  override createDom(tagName: Parameters<ContinuousFlyout["createDom"]>[0]) {
    const root = super.createDom(tagName);
    const defs = svgElement("defs");
    const clip = svgElement("clipPath");
    clip.id = `spw-palette-clip-${++nextClipId}`;
    clip.setAttribute("clipPathUnits", "userSpaceOnUse");
    this.viewportClip = svgElement("rect");
    this.hoverClip = svgElement("rect");
    clip.append(this.viewportClip, this.hoverClip);
    defs.append(clip);
    root.append(defs);
    root.style.overflow = "visible";
    root.style.clipPath = `url(#${clip.id})`;
    root.addEventListener("pointerover", event => {
      if (!(event.target instanceof Node)) return;
      const block = this.getWorkspace().getTopBlocks(false)
        .find(block => block.getSvgRoot()?.contains(event.target as Node));
      if (!block) { this.scheduleClose(); return; }
      clearTimeout(this.closeTimer);
      this.preview = block;
      this.updateClip();
    });
    root.addEventListener("pointerout", event => {
      if (event.relatedTarget instanceof Node && this.preview?.getSvgRoot()?.contains(event.relatedTarget)) return;
      this.scheduleClose();
    });
    root.addEventListener("focusin", event => {
      if (!(event.target instanceof Node)) return;
      clearTimeout(this.closeTimer);
      this.preview = this.getWorkspace().getTopBlocks(false)
        .find(block => block.getSvgRoot()?.contains(event.target as Node));
      this.updateClip();
    });
    root.addEventListener("focusout", () => this.clearPreview());
    root.addEventListener("wheel", () => this.clearPreview(), { capture: true });
    this.getWorkspace().addChangeListener(event => {
      if (event.type === Blockly.Events.VIEWPORT_CHANGE) this.clearPreview();
    });
    return root;
  }

  // Compute the bounded width before positioning: metrics, scrollbars and the
  // editor's available area must all use the same width as the visible panel.
  protected override reflowInternal_() {
    this.workspace_.scale = this.getFlyoutScale();
    const contentWidth = this.getContents().reduce((width, item) =>
      Math.max(width, item.getElement().getBoundingRectangle().getWidth()), 0);
    const width = Math.min(PALETTE_MAX_WIDTH,
      (contentWidth + this.MARGIN * 1.5 + this.tabWidth_) * this.workspace_.scale
      + Blockly.Scrollbar.scrollbarThickness);
    if (this.width_ === width) return;
    this.width_ = width;
    this.position();
    this.targetWorkspace.resizeContents();
    this.targetWorkspace.recordDragTargets();
  }

  override position() {
    super.position();
    this.updateClip();
  }

  override show(definition: Parameters<ContinuousFlyout["show"]>[0]) {
    this.clearPreview();
    super.show(definition);
  }

  override dispose() {
    clearTimeout(this.closeTimer);
    super.dispose();
  }

  private scheduleClose() {
    clearTimeout(this.closeTimer);
    // Allow crossing the narrow scrollbar between the panel and the overflow.
    this.closeTimer = setTimeout(() => this.clearPreview(), 140);
  }

  private clearPreview() {
    clearTimeout(this.closeTimer);
    this.preview = undefined;
    this.updateClip();
  }

  private updateClip() {
    if (!this.viewportClip || !this.hoverClip || !this.svgGroup_) return;
    const width = this.getWidth();
    const height = this.getHeight();
    this.viewportClip.setAttribute("width", String(width));
    this.viewportClip.setAttribute("height", String(height));
    this.hoverClip.setAttribute("width", "0");
    this.hoverClip.setAttribute("height", "0");
    const block = this.preview?.getSvgRoot()?.getBoundingClientRect();
    if (!block) return;
    const panel = this.svgGroup_.getBoundingClientRect();
    if (block.right <= panel.left + width) return;
    const top = Math.max(0, block.top - panel.top - 2);
    const bottom = Math.min(height, block.bottom - panel.top + 2);
    this.hoverClip.setAttribute("x", String(Math.max(0, block.left - panel.left - 2)));
    this.hoverClip.setAttribute("y", String(top));
    this.hoverClip.setAttribute("width", String(block.width + 4));
    this.hoverClip.setAttribute("height", String(Math.max(0, bottom - top)));
  }
}
