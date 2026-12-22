import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

import { localData } from "./vite.config.js";

const at = (path) => fileURLToPath(new URL(path, import.meta.url));

// With SOCAL_SNOW_LEVELS set to a folder that holds level/, the dev server reads the levels from it.
if (process.env.SOCAL_SNOW_LEVELS) process.env.VITE_AVY_DATA_URL = "/levels/";

export default defineConfig({
  root: at("avy"),
  base: "./",
  plugins: [localData("/data", process.env.SOCAL_SNOW_DATA), localData("/levels", process.env.SOCAL_SNOW_LEVELS)],
  server: { fs: { allow: [at("..")] } },
  build: { outDir: at("dist-avy"), emptyOutDir: true },
});
