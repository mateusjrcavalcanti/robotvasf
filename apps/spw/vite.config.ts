import tailwind from "@tailwindcss/vite";
import { defineConfig } from "vite";
import robotvasf from "../../package.json";

export default defineConfig({
  base: process.env.SPW_BASE_PATH || "./",
  plugins: [tailwind(), {
    name: "robotvasf-spw-version",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "version.json", source: JSON.stringify({
        version: robotvasf.version, protocolVersion: 1, revision: process.env.GITHUB_SHA || null,
      }) + "\n" });
    },
  }],
});
