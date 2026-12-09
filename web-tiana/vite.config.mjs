import { defineConfig } from "vite";
import { cpSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const pdfAssets = dirname(require.resolve("pdfjs-dist/package.json"));

export default defineConfig({
  base: "./",
  esbuild: { jsx: "automatic" },
  plugins: [{
    name: "pdf-resources",
    writeBundle({ dir }) {
      for (const name of ["cmaps", "standard_fonts", "wasm"]) {
        cpSync(join(pdfAssets, name), join(dir, "pdf", name), { recursive: true });
      }
      cpSync(join(pdfAssets, "LICENSE"), join(dir, "pdf", "LICENSE"));
    },
  }],
  build: {
    target: "es2022",
    cssCodeSplit: false,
    rolldownOptions: {
      input: "src/app.tsx",
      preserveEntrySignatures: "strict",
      output: {
        entryFileNames: "app.js",
        chunkFileNames: "chunks/[name]-[hash].js",
        assetFileNames: (asset) => asset.names.some((name) => name.endsWith(".css"))
          ? "app.css" : "files/[name]-[hash][extname]",
      },
    },
  },
});
