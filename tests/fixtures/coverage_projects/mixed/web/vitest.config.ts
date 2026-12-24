export default {
  // Classic JSX with a local `h` factory: no React dependency is needed.
  oxc: { jsx: { runtime: 'classic', pragma: 'h', pragmaFrag: 'Fragment' } },
  test: {
    environment: 'node',
    setupFiles: ['../.via/js/via_vitest_setup.mjs'],
    include: ['tests/**/*.test.{ts,tsx}'],
  },
};
