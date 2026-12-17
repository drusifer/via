import { describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

function boom(): any { throw new TypeError('boom'); }
async function boomAsync(): Promise<any> { throw new TypeError('boom'); }

describe('broad raises', () => {
  it('toThrow with the base Error class', () => { expect(() => boom()).toThrow(Error); });
  it('toThrowError with the base Error class', () => { expect(() => boom()).toThrowError(Error); });
  it('rejects.toThrow with the base Error class', async () => {
    await expect(boomAsync()).rejects.toThrow(Error);
  });
  it('toThrow with a message (control)', () => { expect(() => boom()).toThrow('boom'); });
  it('toThrow with a specific class (control)', () => { expect(() => boom()).toThrow(TypeError); });
  it('toThrow with a pattern (control)', () => { expect(() => boom()).toThrow(/boom/); });
  it('toThrow with an error instance (control)', () => { expect(() => boom()).toThrow(new TypeError('boom')); });
  it('bare toThrow is accepted (control)', () => { expect(() => boom()).toThrow(); });
});
