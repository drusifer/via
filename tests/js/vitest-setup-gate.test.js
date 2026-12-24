import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, expect, test, vi } from 'vitest';

// Set before the setup file loads: only the exact value '1' may enable capture.
vi.hoisted(() => { process.env.VIA_CAPTURE = '0'; });
// Imported statically so its hooks wrap the tests in this file, exactly as `setupFiles` would.
import '../../via/data/js/via_vitest_setup.mjs';

const covDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../via/data/js/cov');

test('the capture setup file is a no-op unless VIA_CAPTURE is exactly 1', () => {
  expect(process.env.VIA_CAPTURE).toBe('0');
});

afterAll(() => {
  // Registered after the setup file's own afterAll, so it runs first: nothing may have been created.
  expect(fs.existsSync(covDir)).toBe(false);
});
