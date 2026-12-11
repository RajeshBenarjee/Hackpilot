/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The SPA calls /api/...; in development Vite forwards that to the FastAPI server
// (HACKPILOT_API, default http://127.0.0.1:8000) without the /api prefix. The browser
// then sees one origin, so the session cookie just works.
const api = process.env.HACKPILOT_API ?? "http://127.0.0.1:8000";
const port = Number(process.env.WEB_PORT ?? 5173);
// Hosts the portal may be opened on besides localhost: Cloudflare tunnels, plus
// WEB_ALLOWED_HOSTS (comma-separated) for a named tunnel or your own domain.
const allowedHosts = [".trycloudflare.com", ...(process.env.WEB_ALLOWED_HOSTS ?? "").split(",").map((h) => h.trim()).filter(Boolean)];

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  server: {
    port,
    strictPort: true,
    allowedHosts,
    proxy: {
      "/api": {
        target: api,
        changeOrigin: false,
        rewrite: (p) => p.replace(/^\/api/, ""),
      },
    },
  },
  // `npm run serve`: the production build on the same port, same /api proxy (preview
  // reuses server.proxy). Use it for the event: faster on phones than the dev server.
  preview: { port, strictPort: true, allowedHosts },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
    env: { VITE_API_BASE: "http://hackpilot.test/api" },
  },
});
