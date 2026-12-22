import { defineConfig } from 'vite';

// GitHub Pages serves project sites from /<repo>/, so the built assets have to
// be referenced relatively. In dev the base stays '/' so the local server and
// the test hooks keep working at the root.
export default defineConfig(({ command }) => ({
  base: command === 'build' ? './' : '/',
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
}));
