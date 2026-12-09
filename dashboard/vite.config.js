import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const target = process.env.VITE_API_TARGET || "http://localhost:8000";
export default defineConfig({
  plugins: [react()],
  server: {
    watch: { usePolling: true, interval: 1000 },
    proxy: {
      "/api": { target, rewrite: (path) => path.replace(/^\/api/, "") },
      "/health": target,
    },
  },
});
