import { describe, it, expect } from 'vitest';

function boom() { throw new TypeError('boom'); }
async function boomAsync() { throw new TypeError('boom'); }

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
