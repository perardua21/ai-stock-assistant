import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// npm run dev 하면 5173 포트. /api 요청은 FastAPI(8000)로 넘김
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
