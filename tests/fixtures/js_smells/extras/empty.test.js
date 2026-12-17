// A test file with no describe/it/test calls at all: the analyzer returns no entries.
import { expect } from 'vitest';

export function helperOnly(x) { expect(x).toBe(1); }
