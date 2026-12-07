import {expect,it} from "vitest";
import {PaletteFlyout,PALETTE_SCALE} from "../../../src/components/blockly/palette-flyout";
it("mantém a escala da paleta independente do zoom da área de programação",()=>{
  const flyout=Object.create(PaletteFlyout.prototype) as PaletteFlyout;
  const target={scale:.3};Object.assign(flyout,{targetWorkspace:target});
  expect(flyout.getFlyoutScale()).toBe(PALETTE_SCALE);
  target.scale=3;expect(flyout.getFlyoutScale()).toBe(PALETTE_SCALE);
});
