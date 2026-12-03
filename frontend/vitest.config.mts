import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

// Same "@/..." import alias as tsconfig.json, so tests can import application modules.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
});
