import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the API runs separately (`quej serve`); Vite proxies /api to it.
// Set QUEJ_EXTRA_ORIGINS='["http://localhost:5173"]' on the server so writes pass its Origin check.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
  build: {
    target: "es2022",
    sourcemap: false,
    assetsInlineLimit: 0, // CSP: no data: fonts/scripts; everything is a same-origin file
  },
});
