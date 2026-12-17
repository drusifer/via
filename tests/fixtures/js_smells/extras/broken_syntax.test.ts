import { describe, it, expect } from 'vitest';

describe('broken', () => {
  it('has a real assertion but the file does not parse', () => {
    expect(1 + 1).toBe(2;
  });
