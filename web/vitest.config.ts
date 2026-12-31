import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config";

// Front tests (EM-010): jsdom, Testing Library. Run with `npm test`.
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      exclude: ["**/node_modules/**", "**/* 2.*"],
      css: false,
      // Same dates on every machine and in the CI (EM-087 reference renders).
      env: { TZ: "Europe/Paris" },
    },
  }),
);
