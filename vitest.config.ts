import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./web/src/test/setup.ts'],
    include: ['web/src/**/*.test.ts', 'web/src/**/*.test.tsx'],
  },
});
