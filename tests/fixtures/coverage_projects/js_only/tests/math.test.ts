import { describe, it, expect } from 'vitest';
import { add, clamp } from '../src/math';

describe('math', () => {
  describe('add', () => {
    it('adds two numbers', () => {
      expect(add(1, 2)).toBe(3);
    });

    it('works', () => {
      expect(add(0, 0)).toBe(0);
    });

    it('works', () => {
      expect(add(-1, 1)).toBe(0);
    });

    it.each([
      [1, 1, 2],
      [2, 3, 5],
    ])('adds %i and %i', (a, b, sum) => {
      expect(add(a, b)).toBe(sum);
    });
  });

  describe('clamp', () => {
    it('clamps below the lower bound', () => {
      expect(clamp(-5, 0, 10)).toBe(0);
    });

    it.skip('clamps above the upper bound', () => {
      expect(clamp(50, 0, 10)).toBe(10);
    });

    it('deliberately fails', () => {
      expect(clamp(5, 0, 10)).toBe(6);
    });
  });
});
