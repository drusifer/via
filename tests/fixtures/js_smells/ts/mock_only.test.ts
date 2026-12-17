import { describe, it, expect, vi } from 'vitest';

// TS-only syntax outside any test: no assertions here, so it is never a helper.
type Pair<T> = { a: T; b: T };
const asNumber = <T,>(x: unknown): T => x as T;
enum Mode { Fast, Slow }

describe('mock only', () => {
  it('only toHaveBeenCalled', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    fn();
    expect(fn).toHaveBeenCalled();
  });
  it('only toHaveBeenCalledWith', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    fn(1);
    expect(fn).toHaveBeenCalledWith(1);
  });
  it('only toHaveBeenCalledTimes', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    fn();
    expect(fn).toHaveBeenCalledTimes(1);
  });
  it('only not.toHaveBeenCalled', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    expect(fn).not.toHaveBeenCalled();
  });
  it('two mock matchers only', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    fn(1);
    expect(fn).toHaveBeenCalledTimes(1);
    expect(fn).toHaveBeenLastCalledWith(1);
  });
  it('mock matcher plus a value assertion (control)', () => {
    const fn = vi.fn<(...args: any[]) => any>().mockReturnValue(2);
    expect(fn()).toBe(2);
    expect(fn).toHaveBeenCalled();
  });
  it('mock calls inspected as values (control)', () => {
    const fn = vi.fn<(...args: any[]) => any>();
    fn(1);
    expect(fn.mock.calls).toHaveLength(1);
  });
});
