import { createReadStream, existsSync, statSync } from "node:fs";
import { resolve, sep } from "node:path";

import { defineConfig } from "vite";

const local = process.env.SOCAL_SNOW_DATA && resolve(process.env.SOCAL_SNOW_DATA);
if (local) process.env.VITE_DATA_URL = "/data/";

// With SOCAL_SNOW_DATA set to a folder, the dev server shows that local run in place of the data branch.
function localData() {
  return {
    name: "local-data",
    apply: "serve",
    configureServer(server) {
      if (!local) return;
      server.middlewares.use("/data", (req, res) => {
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
export default defineConfig({ base: "./", plugins: [localData()], optimizeDeps: { exclude: ["maplibre-gl"] } });
