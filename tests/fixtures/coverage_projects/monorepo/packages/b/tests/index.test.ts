import { it, expect } from 'vitest';
import { id_b } from '../src/index';

it('returns its input', () => {
  expect(id_b(7)).toBe(7);
});
