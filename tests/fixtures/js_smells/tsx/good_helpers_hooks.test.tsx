import { afterEach, beforeAll, beforeEach, describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

function build(): any { return { ok: true, name: 'n' }; }
function expectOk(res: { ok: boolean }): void { expect(res.ok).toBe(true); }
const expectNamed = (res: { name: string }, name: string): void => { expect(res.name).toBe(name); };

describe('helpers', () => {
  it('function declaration helper', () => { expectOk(build()); });
  it('arrow helper called twice', () => {
    expectNamed(build(), 'n');
    expectNamed(build(), 'n');
  });
  it('unresolved assert-prefixed helper', () => { assertShape(build()); });
});

describe('beforeEach assertions', () => {
  let res: { ok: boolean; name: string };
  beforeEach(() => { res = build(); expect(res).toBeDefined(); });
  it('no own assertion, hook asserts', () => { res.name; });
  it('own plus hook', () => { expect(res.name).toBe('n'); });
  describe('nested', () => {
    it('inherits the parent hook', () => { res.name; });
  });
});

describe('beforeAll shared setup', () => {
  beforeAll(() => { expectOk(build()); });
  it('relies on beforeAll', () => { build(); });
  it('second test shares the same beforeAll', () => { build(); });
});

describe('afterEach assertions', () => {
  afterEach(() => { expect(build().ok).toBe(true); });
  it('verified in afterEach', () => { build(); });
});
