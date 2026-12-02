import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

/**
 * O frontend sempre chama `/api/...` — caminho relativo, nunca URL absoluta.
 *
 * Em desenvolvimento o proxy abaixo encaminha para o contêiner da API, o que
 * elimina CORS e o problema de cookie entre portas. Em produção o proxy do
 * Coolify faz o mesmo papel no mesmo domínio (ADR-0022). Assim o código do
 * navegador é idêntico nos dois ambientes.
 */
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 3000,
    // O código vem de volume montado; sem polling o contêiner não vê as mudanças.
    watch: { usePolling: true, interval: 300 },
    proxy: {
      "/api": {
        target: process.env.API_PROXY_TARGET ?? "http://api:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  build: { outDir: "dist", sourcemap: true },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});
