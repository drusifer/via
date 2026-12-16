// via wrapper config (Sprint 29, ADR-29-1). Static file: nothing is interpolated into it.
// Inputs arrive only through the environment: VIA_USER_CONFIG (the user's own vitest config,
// loaded but never modified), VIA_JS_OUT (via's output directory). The user's config file is untouched.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const setupFile = path.join(here, 'via_vitest_setup.mjs');

// This file lives in <project>/.via/js, but vitest is installed next to the JS project (possibly a
// subdirectory such as web/), so packages are resolved from the working directory, never from here.
const fromCwd = createRequire(path.join(process.cwd(), 'package.json'));
// The argument is always a file found by require.resolve() for a fixed package name (never user input).
// eslint-disable-next-line no-unsanitized/method
const importFile = (file) => import(pathToFileURL(file).href);
const { mergeConfig } = await importFile(fromCwd.resolve('vitest/config'));

async function loadVite() {
  const vitestDir = path.dirname(fromCwd.resolve('vitest/package.json'));
  const fromVitest = createRequire(path.join(vitestDir, 'package.json'));
  return await importFile(fromVitest.resolve('vite'));
}

async function loadUserConfig(env) {
  const userPath = process.env.VIA_USER_CONFIG;
  if (!userPath) return {};
  const { loadConfigFromFile } = await loadVite();
  const loaded = await loadConfigFromFile(env, userPath);
  return loaded?.config ?? {};
}

function writeRootsHint(out, include) {
  // Raw coverage.include strings only; via parses them in Python (never in this file).
  if (!out || !Array.isArray(include)) return;
  const strings = include.filter((v) => typeof v === 'string').slice(0, 64);
  const flags = fs.constants.O_WRONLY | fs.constants.O_CREAT | fs.constants.O_EXCL | (fs.constants.O_NOFOLLOW || 0);
  const fd = fs.openSync(path.join(out, 'roots.json'), flags, 0o600);
  try {
    fs.writeSync(fd, JSON.stringify({ coverage_include: strings }));
  } finally {
    fs.closeSync(fd);
  }
}

export default async (env) => {
  const out = process.env.VIA_JS_OUT || '';
  const user = await loadUserConfig(env);
  const merged = mergeConfig(user, { test: { setupFiles: [setupFile] } });
  const test = merged.test || (merged.test = {});
  try {
    writeRootsHint(out, test.coverage?.include);
  } catch { /* hint only */ }
  // Overrides that capture requires (ADR-29-1): forked, isolated workers, no coverage provider, JSON results.
  test.pool = 'forks';
  test.isolate = true;
  test.watch = false;
  test.coverage = { ...(test.coverage || {}), enabled: false };
  test.reporters = out
    ? ['default', ['json', { outputFile: path.join(out, 'results.json') }]]
    : ['default'];
  if (!test.setupFiles.includes(setupFile)) test.setupFiles = [...test.setupFiles, setupFile];
  return merged;
};
