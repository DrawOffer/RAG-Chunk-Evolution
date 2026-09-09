import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/postcss";
import { fileURLToPath, URL } from "node:url";
export default defineConfig({
  base: "./",
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  css: { postcss: { plugins: [tailwindcss()] } },
  // Keep development requests on one origin; the backend still controls records.
  server: {
    strictPort: true,
    proxy: {
      "^/supplement/((collection|workflow)\\.json|batch-\\d+/(packet\\.json|sources/|api/))": {
        target: "http://127.0.0.1:8876",
        changeOrigin: true,
        configure(proxy) {
          proxy.on("proxyReq", (req) => req.removeHeader("origin"));
        },
      },
      "/api": {
        target: "http://127.0.0.1:8876",
        changeOrigin: true,
        configure(proxy) {
          proxy.on("proxyReq", (req) => req.removeHeader("origin"));
        },
      },
      "/packet.json": { target: "http://127.0.0.1:8876", changeOrigin: true },
      "/study": { target: "http://127.0.0.1:8876", changeOrigin: true },
      "/coverage": { target: "http://127.0.0.1:8876", changeOrigin: true },
      "/next/api": {
        target: "http://127.0.0.1:8876",
        changeOrigin: true,
        configure(proxy) {
          proxy.on("proxyReq", (req) => req.removeHeader("origin"));
        },
      },
      "/next/packet.json": { target: "http://127.0.0.1:8876", changeOrigin: true },
      "/next/assets": { target: "http://127.0.0.1:8876", changeOrigin: true },
      "/assets": { target: "http://127.0.0.1:8876", changeOrigin: true },
    },
  },
});
