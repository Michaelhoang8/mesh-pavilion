import { defineConfig } from "vite";
export default defineConfig({
  root: "web",
  publicDir: false,
  build: { outDir: "../web-dist", emptyOutDir: true },
});
