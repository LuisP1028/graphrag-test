import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const isPages = mode === "pages";
  return {
    base: isPages ? "./" : "/",
    plugins: [react()],
    define: {
      "import.meta.env.VITE_STATIC_PAGES": JSON.stringify(isPages ? "true" : "false"),
    },
    build: isPages
      ? {
          outDir: "../docs",
          emptyOutDir: true,
        }
      : undefined,
    server: {
      host: "127.0.0.1",
      port: 5173,
      proxy: {
        "/api": {
          target: "http://127.0.0.1:8000",
          changeOrigin: true,
        },
      },
    },
  };
});
