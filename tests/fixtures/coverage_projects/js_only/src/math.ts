export function add(a: number, b: number): number {
  return a + b;
}

export function clamp(value: number, lo: number, hi: number): number {
  if (value < lo) {
    return lo;
  }
  if (value > hi) {
    return hi;
  }
  return value;
}

export function neverCalled(): string {
  return 'uncovered';
}
