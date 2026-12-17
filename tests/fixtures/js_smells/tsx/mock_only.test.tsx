import { describe, it, expect, vi } from 'vitest';

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;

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
