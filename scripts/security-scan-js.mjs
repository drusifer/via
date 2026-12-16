// JS/TS SAST runner for `make security-scan-js` (Tank). Rules live in eslint.config.js.
// Exit 1 on any error-level finding, parse failure, or ZERO files scanned (a gap, never a pass).
import { ESLint } from 'eslint';

const eslint = new ESLint({ cwd: process.cwd() });
const results = await eslint.lintFiles(['.']);

let errors = 0;
let warnings = 0;
let suppressed = 0;
for (const r of results) {
  errors += r.errorCount;
  warnings += r.warningCount;
  suppressed += (r.suppressedMessages || []).length;
}

const formatter = await eslint.loadFormatter('stylish');
const text = await formatter.format(results);
if (text.trim()) console.log(text);

const files = results.length;
const findings = errors + warnings;
console.log(`SAST: JS/TS: eslint-plugin-security, ${files} files, ${findings} findings (${errors} errors, ${warnings} warnings, ${suppressed} suppressed inline)`);

if (files === 0) {
  console.error('GAP: zero JS/TS files scanned. This is not a pass; check eslint.config.js ignores.');
  process.exit(1);
}
if (errors > 0) {
  console.error(`FAIL: ${errors} error-level SAST finding(s).`);
  process.exit(1);
}
