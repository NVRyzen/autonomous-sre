import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API = process.env.SRE_API_URL ?? "http://localhost:8000";

// In dev, proxy API calls to FastAPI; in production FastAPI serves ui/dist itself.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(
      ["/incidents", "/scenarios", "/audit", "/healthz"].map((p) => [p, API]),
    ),
  },
});
