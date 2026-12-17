import assert from 'node:assert';
import { describe, it, expect, expectTypeOf, vi } from 'vitest';

// Plain JS: must also parse under the TS and TSX grammars (the corpus test copies it to .ts/.tsx).
function add(a, b) { return a + b; }

describe('good assertions', () => {
  it('plain matcher', () => { expect(add(1, 2)).toBe(3); });
  it('two matchers', () => {
    expect(add(1, 2)).toBeGreaterThan(2);
    expect(add(1, 2)).toBeLessThan(4);
  });
  it('negated matcher', () => { expect(add(1, 2)).not.toBe(4); });
  it('resolves', async () => { await expect(Promise.resolve(1)).resolves.toBe(1); });
  it('rejects', async () => { await expect(Promise.reject(new Error('x'))).rejects.toThrow('x'); });
  it('soft assertion', () => { expect.soft(add(1, 1)).toBe(2); });
  it('toThrow with message', () => { expect(() => { throw new Error('boom'); }).toThrow('boom'); });
  it('bare toThrow is accepted', () => { expect(() => { throw new Error('boom'); }).toThrow(); });
  it('node assert call', () => { assert(add(1, 2) === 3); });
  it('node assert member', () => { assert.equal(add(1, 2), 3); });
  it('chai method chain', () => { expect(add(1, 2)).to.be.a('number'); });
  it('chai property chain', () => { expect(add(1, 2) > 0).to.be.true; });
  it('expectTypeOf', () => { expectTypeOf(add(1, 2)).toBeNumber(); });
  it('loop over a non-empty literal', () => {
    for (const n of [1, 2, 3]) { expect(add(n, 0)).toBe(n); }
  });
  it('forEach over a non-empty literal', () => {
    [1, 2].forEach(n => expect(add(n, 0)).toBe(n));
  });
  it('mock call plus value assertion', () => {
    const fn = vi.fn();
    fn(1);
    expect(fn).toHaveBeenCalledWith(1);
    expect(fn.mock.calls).toHaveLength(1);
  });
  it('different references', () => {
    const a = { x: 1 };
    const b = { x: 1 };
    expect(a).toEqual(b);
    expect(a).not.toBe(b);
  });
  it('try that rethrows', () => {
    try { expect(add(1, 2)).toBe(3); } catch (e) { throw e; }
  });
  it('expression bodied arrow', () => expect(add(2, 2)).toBe(4));
});
