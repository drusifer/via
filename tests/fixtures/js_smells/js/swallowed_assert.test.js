import { describe, it, expect } from 'vitest';

function run() { return 2; }
async function run2() { return 2; }
function cleanup() {}

describe('swallowed assert', () => {
  it('assertion in try with an empty catch', () => {
    try { expect(run()).toBe(2); } catch (e) {}
  });
  it('catch that only logs', () => {
    try { expect(run()).toBe(2); } catch (e) { console.log(e); }
  });
  it('catch without a binding', () => {
    try { expect(run()).toBe(2); } catch { }
  });
  it('awaited call and assertion in try', async () => {
    try { await run2(); expect(run()).toBe(2); } catch (e) { return; }
  });
  it('swallowed tautology', () => {
    try { expect(true).toBe(true); } catch (e) {}
  });
  it('catch rethrows (control)', () => {
    try { expect(run()).toBe(2); } catch (e) { throw e; }
  });
  it('finally only (control)', () => {
    try { expect(run()).toBe(2); } finally { cleanup(); }
  });
  it('assertion in catch plus an unconditional one (control)', () => {
    try { run(); } catch (e) { expect(e.message).toBe('x'); }
    expect(run()).toBe(2);
  });
});
