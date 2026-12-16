import { defineConfig } from "vite";
import fs from "fs";
import path from "path";

export default defineConfig({
  plugins: [
    {
      name: "copy-manifest",
      closeBundle() {
        fs.copyFileSync(
          path.resolve(__dirname, "manifest.json"),
          path.resolve(__dirname, "dist/manifest.json")
        );
      },
    },
  ],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        sidepanel: path.resolve(__dirname, "src/sidepanel/sidepanel.html"),
        "service-worker": path.resolve(__dirname, "src/background/service-worker.ts"),
      },
      output: {
        entryFileNames: (chunk) => {
          if (chunk.name === "service-worker") return "service-worker.js";
          return "assets/[name].js";
        },
      },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
  },
});
