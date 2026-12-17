import { describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

describe('no matcher', () => {
  it('expect without a matcher', () => { expect(1 + 1); });
  it('matcher name without a call', () => { expect(1 + 1).toBeTruthy; });
  it('negation only', () => { expect(1 + 1).not; });
  it('dangling expect next to a real assertion', () => {
    expect(1 + 1);
    expect(2 + 2).toBe(4);
  });
  it('awaited resolves without a matcher', async () => {
    await expect(Promise.resolve(1)).resolves;
  });
  it('chai property chain is a matcher (control)', () => { expect(1 + 1 > 0).to.be.true; });
  it('proper matcher (control)', () => { expect(1 + 1).toBe(2); });
});
