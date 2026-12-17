import { describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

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
