import { createReadStream, existsSync, statSync } from "node:fs";
import { resolve, sep } from "node:path";

import { defineConfig } from "vite";

const data = process.env.SOCAL_SNOW_DATA;
if (data) process.env.VITE_DATA_URL = "/data/";

// Serves a local folder at a path, so the dev server can show a local run in place of the data branch.
export function localData(path, folder) {
  const local = folder && resolve(folder);
  return {
    name: `local${path}`,
    apply: "serve",
    configureServer(server) {
      if (!local) return;
      server.middlewares.use(path, (req, res) => {
        const file = resolve(local, `.${decodeURIComponent(req.url.split("?")[0])}`);
        if (!file.startsWith(local + sep) || !existsSync(file) || !statSync(file).isFile()) {
          res.statusCode = 404;
          res.end();
          return;
        }
        res.setHeader("Content-Type", "application/json");
        createReadStream(file).pipe(res);
      });
    },
  };
}

// pre-bundling the map library breaks the address of its worker
export default defineConfig({ base: "./", plugins: [localData("/data", data)], optimizeDeps: { exclude: ["maplibre-gl"] } });
