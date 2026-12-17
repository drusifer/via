import { describe, it, expect } from 'vitest';

// TS-only syntax outside any test: no assertions here, so it is never a helper.
type Pair<T> = { a: T; b: T };
const asNumber = <T,>(x: unknown): T => x as T;
enum Mode { Fast, Slow }

function run(): any { return 1; }
async function run2(): Promise<any> { throw new Error('x'); }
function run3(): any { return [1, 2]; }
function run4(cb: () => void): void { cb(); }

describe('conditional only', () => {
  it('assertion only in an if', () => {
    if (run() > 0) { expect(run()).toBe(1); }
  });
  it('loop over a variable', () => {
    const xs = run3();
    for (const x of xs) { expect(x).toBeGreaterThan(0); }
  });
  it('forEach over a variable', () => {
    const xs = run3();
    xs.forEach(x => { expect(x).toBeGreaterThan(0); });
  });
  it('loop over an empty literal', () => {
    for (const x of []) { expect(x).toBe(1); }
  });
  it('forEach over an empty literal', () => {
    [].forEach(x => { expect(x).toBe(1); });
  });
  it('assertion only in a catch', async () => {
    try { await run2(); } catch (e: any) { expect(e.message).toBe('x'); }
  });
  it('assertion only in a switch case', () => {
    switch (run()) {
      case 1: expect(run()).toBe(1); break;
      default: break;
    }
  });
  it('arrow callback never invoked', () => {
    const check = () => { expect(run()).toBe(1); };
  });
  it('function declaration never called', () => {
    function check() { expect(run()).toBe(1); }
  });
  it('expect.assertions guard (control)', async () => {
    expect.assertions(1);
    try { await run2(); } catch (e: any) { expect(e.message).toBe('x'); }
  });
  it('expect.hasAssertions guard (control)', () => {
    expect.hasAssertions();
    run3().forEach(x => { expect(x).toBeGreaterThan(0); });
  });
  it('loop over a non-empty literal (control)', () => {
    for (const x of [1, 2]) { expect(x).toBeGreaterThan(0); }
  });
  it('callback is invoked (control)', () => {
    const check = () => { expect(run()).toBe(1); };
    check();
  });
  it('callback is passed on (control)', () => {
    const check = () => { expect(run()).toBe(1); };
    run4(check);
  });
  it('conditional plus unconditional (control)', () => {
    if (run() > 0) { expect(run()).toBe(1); }
    expect(run()).toBeGreaterThan(0);
  });
});
