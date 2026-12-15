import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

function nodeModule(name: string): string {
  return fileURLToPath(new URL(`./node_modules/${name}`, import.meta.url));
}

export default defineConfig({
  esbuild: {
    jsx: "automatic",
  },
  server: {
    fs: {
      allow: [".."],
    },
  },
  resolve: {
    alias: [
      { find: /^react$/, replacement: nodeModule("react") },
      {
        find: /^@testing-library\/react$/,
        replacement: nodeModule("@testing-library/react"),
      },
      {
        find: /^@testing-library\/user-event$/,
        replacement: nodeModule("@testing-library/user-event"),
      },
      { find: /^vitest$/, replacement: nodeModule("vitest") },
    ],
  },
  test: {
    environment: "jsdom",
    include: [
      "src/**/*.{test,spec}.{ts,tsx}",
      "../tests/**/*.{test,spec}.{ts,tsx}",
    ],
    setupFiles: ["./vitest.setup.ts"],
  },
});
