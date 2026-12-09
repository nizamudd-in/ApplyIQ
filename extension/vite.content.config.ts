import { defineConfig } from "vite";
import path from "path";

export default defineConfig({
  build: {
    outDir: "dist",
    emptyOutDir: false,
    lib: {
      entry: path.resolve(__dirname, "src/content/content-script.ts"),
      name: "JobPilotContentScript",
      formats: ["iife"],
      fileName: () => "content-script.js",
    },
  },
});
