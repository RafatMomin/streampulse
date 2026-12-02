import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    // The player SDK lives in ../packages/player-sdk (outside the Vite root); allow serving it.
    fs: { allow: [".", "../packages"] },
  },
});
