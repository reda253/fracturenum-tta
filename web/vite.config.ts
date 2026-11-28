import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          if (id.includes("maplibre-gl")) return "maplibre";
          if (id.includes("echarts") || id.includes("zrender")) return "echarts";
        },
      },
    },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
