import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Port 5173 is whitelisted in the backend's CORS_ORIGINS, so do not let Vite drift to another port.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
});
