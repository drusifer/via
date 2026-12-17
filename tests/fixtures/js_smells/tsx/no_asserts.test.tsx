import { beforeEach, describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

function build(): any { return { ok: true }; }
function setup(): any { build(); }

describe('no asserts', () => {
  it('calls code and checks nothing', () => { build(); });
  it('empty body', () => {});
  it('helper without an assertion does not rescue', () => { setup(); });
  it('async and awaits nothing checkable', async () => { await Promise.resolve(build()); });
  it('assertion only in a comment', () => {
    // expect(build().ok).toBe(true);
    build();
  });
  it('assertion text only in a string', () => {
    const text = 'expect(build().ok).toBe(true)';
    void text;
  });
  it('control with a real assertion', () => { expect(build().ok).toBe(true); });
});

describe('hook scoping', () => {
  describe('with a hook', () => {
    beforeEach(() => { expect(build().ok).toBe(true); });
    it('covered by its own hook', () => { build(); });
  });
  describe('sibling without a hook', () => {
    it('the hook of a sibling suite does not apply', () => { build(); });
  });
});
