import { it, expect } from 'vitest';
import { double } from './util';

it('doubles', () => {
  expect(double(2)).toBe(4);
});
