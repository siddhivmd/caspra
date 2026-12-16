import { defineConfig } from "vite";

// Backend for the dev server proxy. In docker compose this is http://api:8000.
const apiTarget = process.env.VITE_API_PROXY ?? "http://127.0.0.1:8000";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/admin/api": apiTarget,
      "/api": apiTarget,
    },
  },
});
