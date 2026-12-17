// Security-only ESLint config (SAST for JS/TS/JSX/TSX). Not a style linter.
// Run via `make security-scan-js`. Owner: Tank (mechanism), Switch (scope).
import security from 'eslint-plugin-security';
import noUnsanitized from 'eslint-plugin-no-unsanitized';
import tseslint from 'typescript-eslint';

const SOURCE = ['**/*.{js,mjs,cjs,jsx,ts,tsx,mts,cts}'];

export default [
  {
    // Never scan deps, build output, caches, or intentionally-bad fixtures.
    ignores: [
      '**/node_modules/**',
      'coverage/**',
      '**/dist/**',
      '**/build/**',
      '.via/**',
      '.venv/**',
      'test-results/**',
      'playwright-report/**',
      '**/fixtures/**',
      'tests/e2e/fixture/**',
      'tests/uat_project/**',
      // Agent evidence/UAT scripts (e.g. agents/trin/**/shot.mjs) are team artifacts, not shipped project source.
      'agents/**',
    ],
  },
  {
    files: SOURCE,
    languageOptions: {
      // TS parser also handles plain JS; JSX/TSX enabled by file extension.
      parser: tseslint.parser,
      parserOptions: { ecmaFeatures: { jsx: true } },
      sourceType: 'module',
    },
    plugins: { security, 'no-unsanitized': noUnsanitized },
    rules: {
      ...security.configs.recommended.rules,
      // DOM-insertion sinks (innerHTML, insertAdjacentHTML, document.write, ...)
      // `esc` (via/web/static/utils.js) HTML-escapes & < >; it is the project's
      // sanctioned sanitiser, so interpolations wrapped in esc() are accepted.
      // Anything else interpolated into an HTML sink is a finding.
      'no-unsanitized/method': ['error', { escape: { methods: ['esc'] } }],
      'no-unsanitized/property': ['error', { escape: { methods: ['esc'] } }],
      // Code-injection sinks.
      'no-eval': 'error',
      'no-implied-eval': 'off', // needs type info; covered by no-eval + detect-eval-with-expression
      'no-new-func': 'error',
      'no-script-url': 'error',
    },
  },
];
