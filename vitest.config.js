import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/js/**/*.test.js'],
    coverage: {
      // Keep Vitest's report out of coverage/ itself: its clean step must never wipe
      // the `via coverage report` HTML report that lives there.
      reportsDirectory: 'coverage/js',
    },
  },
});
