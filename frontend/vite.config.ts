// Vite settings. During development (npm run dev) the API calls are passed on to
// FastAPI on port 8000, so the page and the API seem to come from one address.
// In production FastAPI serves the built page itself (frontend/dist).
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const api = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/ask": api,
      "/acts": api,
      "/section": api,
      "/health": api,
    },
  },
});
