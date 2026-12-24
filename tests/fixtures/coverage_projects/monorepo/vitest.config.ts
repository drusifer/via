export default {
  test: {
    environment: 'node',
    include: ['packages/*/tests/**/*.test.ts'],
    setupFiles: ['./.via/js/via_vitest_setup.mjs'],
  },
};
