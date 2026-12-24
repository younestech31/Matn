import path from 'node:path';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const rootDir = path.dirname(fileURLToPath(import.meta.url));

/**
 * Production build emits a single self-contained IIFE script (web/build/matn-ui.js)
 * and a single CSS file (web/build/matn-ui.css) so web/build_web.py can embed them
 * into one offline HTML file with strict SHA-256 CSP and zero external requests.
 */
export default defineConfig(({ command }) => {
  const isBuild = command === 'build';
  if (isBuild) {
    process.env.NODE_ENV = 'production';
  }
  return {
    plugins: [
      react({
        jsxRuntime: 'automatic',
      }),
    ],
    esbuild: {
      jsx: 'automatic',
      jsxDev: !isBuild,
    },
    define: {
      'process.env.NODE_ENV': JSON.stringify(isBuild ? 'production' : 'development'),
    },
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:3000',
          changeOrigin: false,
        },
      },
    },
    build: {
      outDir: path.resolve(rootDir, 'web/build'),
      emptyOutDir: true,
      cssCodeSplit: false,
      sourcemap: false,
      target: 'es2020',
      lib: {
        entry: path.resolve(rootDir, 'web/src/main.tsx'),
        name: 'MatnReactApp',
        formats: ['iife'],
        fileName: () => 'matn-ui.js',
      },
      rollupOptions: {
        // Bundle React, ReactDOM, TanStack Query, and all UI deps inside the IIFE.
        external: [],
        output: {
          inlineDynamicImports: true,
          entryFileNames: 'matn-ui.js',
          assetFileNames: (assetInfo) => {
            const name = assetInfo.name || '';
            if (name.endsWith('.css')) {
              return 'matn-ui.css';
            }
            return 'assets/[name][extname]';
          },
        },
      },
    },
  };
});
