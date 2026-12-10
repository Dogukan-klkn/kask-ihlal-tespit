import swc from 'unplugin-swc';
import { defineConfig } from 'vitest/config';

// End-to-end tests run against a separate database (traffic_test), recreated on every run.
export default defineConfig({
  plugins: [swc.vite({ module: { type: 'es6' } })],
  test: {
    globals: true,
    root: './',
    include: ['test/**/*.e2e-spec.ts'],
    globalSetup: ['test/global-setup.ts'],
    fileParallelism: false,
    testTimeout: 30000,
    hookTimeout: 120000,
  },
});
