import { describe, it, expect } from 'vitest';

// TS-only syntax outside any test: no assertions here, so it is never a helper.
type Pair<T> = { a: T; b: T };
const asNumber = <T,>(x: unknown): T => x as T;
enum Mode { Fast, Slow }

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
