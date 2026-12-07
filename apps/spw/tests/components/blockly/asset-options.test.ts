import { afterEach, expect, it } from "vitest";
import { assetOptions, rememberAssetNames, setSerAssets } from "../../../src/components/blockly/asset-options";
import { migrateMediaWorkspace } from "../../../src/components/blockly/migrate-media-workspace";

afterEach(() => { setSerAssets([]); rememberAssetNames({}); });

it("offers only files compatible with each media block", () => {
  setSerAssets([
    { name: "foto.png", sha256: "a".repeat(64), size: 1, kind: "images" },
    { name: "filme.mp4", sha256: "b".repeat(64), size: 1, kind: "videos" },
    { name: "som.wav", sha256: "c".repeat(64), size: 1, kind: "audio" },
  ]);
  expect(assetOptions("images")).toEqual([["foto.png", "foto.png"]]);
  expect(assetOptions("videos")).toEqual([["filme.mp4", "filme.mp4"]]);
  expect(assetOptions("audio")).toEqual([["som.wav", "som.wav"]]);
});

it("keeps the file selected by a saved project when migrating its old text input", () => {
  const old = { blocks: { blocks: [{ type: "display_show_image", inputs: {
    FILE: { shadow: { type: "text", fields: { TEXT: "foto.png" } } },
  } }] } };
  const migrated = migrateMediaWorkspace(old);
  const block = migrated.blocks.blocks[0] as Record<string, unknown>;
  expect((block.fields as Record<string, unknown>).FILE).toBe("foto.png");
  expect(migrated.blocks.blocks[0].inputs.FILE).toBeUndefined();
  expect(old.blocks.blocks[0].inputs.FILE).toBeDefined();
  rememberAssetNames(migrated);
  expect(assetOptions("images")).toEqual([["foto.png — indisponível", "foto.png"]]);
});

it("marks an incompatible file saved in an image block as unavailable", () => {
  rememberAssetNames({ blocks: [{ type: "display_show_image", fields: { FILE: "som.wav" } }] });
  expect(assetOptions("images")).toEqual([["som.wav — indisponível", "som.wav"]]);
  expect(assetOptions("audio")).toEqual([["Nenhum arquivo", ""]]);
});
