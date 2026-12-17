import { describe, it, expect } from 'vitest';

// TS-only syntax outside any test: no assertions here, so it is never a helper.
type Pair<T> = { a: T; b: T };
const asNumber = <T,>(x: unknown): T => x as T;
enum Mode { Fast, Slow }

function run(): any { return 1; }
async function runAsync(): Promise<any> { return 1; }
function boom(): any { throw new Error('boom'); }

describe('not throw only', () => {
  it('only not.toThrow', () => { expect(() => run()).not.toThrow(); });
  it('only not.toThrowError', () => { expect(() => run()).not.toThrowError(); });
  it('awaited resolves.not.toThrow', async () => {
    await expect(runAsync()).resolves.not.toThrow();
  });
  it('not.toThrow plus a value assertion (control)', () => {
    expect(() => run()).not.toThrow();
    expect(run()).toBe(1);
  });
  it('positive toThrow (control)', () => { expect(() => boom()).toThrow('boom'); });
});
