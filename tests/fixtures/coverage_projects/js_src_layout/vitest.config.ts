export default {
  test: { environment: 'node', include: ['src/**/*.test.ts'], setupFiles: ['./.via/js/via_vitest_setup.mjs'] },
};
