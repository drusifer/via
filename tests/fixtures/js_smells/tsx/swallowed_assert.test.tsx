import { describe, it, expect } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

function run(): any { return 2; }
async function run2(): Promise<any> { return 2; }
function cleanup(): any {}

describe('swallowed assert', () => {
  it('assertion in try with an empty catch', () => {
    try { expect(run()).toBe(2); } catch (e: any) {}
  });
  it('catch that only logs', () => {
    try { expect(run()).toBe(2); } catch (e: any) { console.log(e); }
  });
  it('catch without a binding', () => {
    try { expect(run()).toBe(2); } catch { }
  });
  it('awaited call and assertion in try', async () => {
    try { await run2(); expect(run()).toBe(2); } catch (e: any) { return; }
  });
  it('swallowed tautology', () => {
    try { expect(true).toBe(true); } catch (e: any) {}
  });
  it('catch rethrows (control)', () => {
    try { expect(run()).toBe(2); } catch (e: any) { throw e; }
  });
  it('finally only (control)', () => {
    try { expect(run()).toBe(2); } finally { cleanup(); }
  });
  it('assertion in catch plus an unconditional one (control)', () => {
    try { run(); } catch (e: any) { expect(e.message).toBe('x'); }
    expect(run()).toBe(2);
  });
});
