import assert from 'node:assert';
import { describe, it, expect, expectTypeOf, vi } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

// Typed variant of js/good_assertions.test.js: same titles and expected results.
function add(a: number, b: number): number { return a + b; }

describe('good assertions', () => {
  it('plain matcher', () => { expect<number>(add(1, 2)).toBe(3 as number); });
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
  it('node assert call', () => { assert(add(1, 2)! === (3 satisfies number)); });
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
    const fn = vi.fn<(...args: any[]) => any>();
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
    try { expect(add(1, 2)).toBe(3); } catch (e: any) { throw e; }
  });
  it('expression bodied arrow', () => { const el = <Box n={add(2, 2)} />; void el; return expect(add(2, 2)).toBe(4); });
});
