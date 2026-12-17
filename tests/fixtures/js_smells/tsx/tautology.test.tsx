import { describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

function stable(): any { return 42; }
function isOk(): any { return true; }

describe('tautology', () => {
  it('literal true', () => { const el = <i>{String(true)}</i>; void el; expect(true).toBe(true); });
  it('same literal number', () => { expect(1).toEqual(1); });
  it('truthy literal', () => { expect('x').toBeTruthy(); });
  it('self compare of an identifier', () => {
    const x: object = {};
    expect(x).toBe(x);
  });
  it('self compare of a member chain', () => {
    const o = { a: { b: 1 } };
    expect(o.a.b).toStrictEqual(o.a.b);
  });
  it('length greater or equal zero', () => {
    const xs: number[] = [];
    expect(xs.length).toBeGreaterThanOrEqual(0);
  });
  it('toBeDefined on a literal', () => { expect(5).toBeDefined(); });
  it('null literal', () => { expect(null).toBeNull(); });
  it('tautology next to a real assertion', () => {
    expect(true).toBe(true);
    expect(1 + 1).toBe(2);
  });
});

describe('not tautologies', () => {
  it('different values', () => { expect(1 + 1).toBe(2); });
  it('calls on both sides are not compared textually', () => { expect(stable()).toBe(stable()); });
  it('computed value against a literal', () => { expect(isOk()).toBe(true); });
  it('length greater than zero', () => {
    const xs = [1];
    expect(xs.length).toBeGreaterThan(0);
  });
});
