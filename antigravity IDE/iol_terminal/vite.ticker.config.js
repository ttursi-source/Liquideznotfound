import { defineConfig } from "vite";

export default defineConfig({
  build: {
    outDir: "static",
    emptyOutDir: false,
    sourcemap: false,
    rollupOptions: {
      input: "ticker-marquee.jsx",
      output: {
        entryFileNames: "ticker-marquee.js",
        chunkFileNames: "ticker-marquee-[hash].js",
        assetFileNames: "ticker-marquee-[name][extname]",
      },
    },
  },
});
