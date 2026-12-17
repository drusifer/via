import { beforeEach, describe, it, expect } from 'vitest';

// TS-only syntax outside any test: no assertions here, so it is never a helper.
type Pair<T> = { a: T; b: T };
const asNumber = <T,>(x: unknown): T => x as T;
enum Mode { Fast, Slow }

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
