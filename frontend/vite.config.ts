import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      // The e2e run (npm run test:e2e) starts its own backend on another port.
      "/api": process.env.BOQ_API_URL ?? "http://127.0.0.1:8000",
    },
  },
  test: {
    // Globals make Testing Library clean up the DOM after each test automatically.
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    css: true,
    // Playwright specs live in e2e/ and run with `npm run test:e2e`, never through vitest.
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
