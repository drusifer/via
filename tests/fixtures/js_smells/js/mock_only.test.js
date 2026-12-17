import { describe, it, expect, vi } from 'vitest';

describe('mock only', () => {
  it('only toHaveBeenCalled', () => {
    const fn = vi.fn();
    fn();
    expect(fn).toHaveBeenCalled();
  });
  it('only toHaveBeenCalledWith', () => {
    const fn = vi.fn();
    fn(1);
    expect(fn).toHaveBeenCalledWith(1);
  });
  it('only toHaveBeenCalledTimes', () => {
    const fn = vi.fn();
    fn();
    expect(fn).toHaveBeenCalledTimes(1);
  });
  it('only not.toHaveBeenCalled', () => {
    const fn = vi.fn();
    expect(fn).not.toHaveBeenCalled();
  });
  it('two mock matchers only', () => {
    const fn = vi.fn();
    fn(1);
    expect(fn).toHaveBeenCalledTimes(1);
    expect(fn).toHaveBeenLastCalledWith(1);
  });
  it('mock matcher plus a value assertion (control)', () => {
    const fn = vi.fn().mockReturnValue(2);
    expect(fn()).toBe(2);
    expect(fn).toHaveBeenCalled();
  });
  it('mock calls inspected as values (control)', () => {
    const fn = vi.fn();
    fn(1);
    expect(fn.mock.calls).toHaveLength(1);
  });
});
