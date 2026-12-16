import { it, expect } from 'vitest';
import { id_a } from '../src/index';

it('returns its input', () => {
  expect(id_a(7)).toBe(7);
});
