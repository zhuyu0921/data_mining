import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: '/services/dm-platform-api/workbench/',
  plugins: [react()],
  test: {
    environment: 'jsdom',
    fileParallelism: false,
    setupFiles: ['./src/tests/setup.ts'],
    css: true,
  },
});
