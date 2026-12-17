import { describe, it, expect } from 'vitest';

function run() { return 1; }
async function runAsync() { return 1; }
function boom() { throw new Error('boom'); }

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
