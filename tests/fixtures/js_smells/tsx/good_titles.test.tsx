// Globals style (vitest `globals: true`): no import on purpose.

// TSX-only syntax outside any test: JSX and a `<T,>` generic arrow, no assertions (never a helper).
type Pair<T> = { a: T; b: T };
const Box = (p: { n: number }) => <b>{p.n}</b>;
const id = <T,>(x: T): T => x;
const frame = <><Box n={1} />{id('x')}</>;
describe('titles', () => {
  it('plain', () => { expect(1 + 1).toBe(2); });
  test('test alias', () => { expect(2 + 2).toBe(4); });
  it(`template literal title`, () => { expect(1 + 2).toBe(3); });
  it('duplicate', () => { expect(1 + 1).toBe(2); });
  it('duplicate', () => {
    expect(2 + 2).toBe(4);
    expect(3 + 3).toBe(6);
  });
  it.each<[number, number, number]>([[1, 1, 2], [2, 3, 5]])('adds %i and %i', (a, b, sum) => { expect(a + b).toBe(sum); });
  it.each<string>(['a', 'b'])('named %s', (s: string) => { expect(s.length).toBe(1); });
  it.each([{ a: 1, b: 2 }])('object $a and $b', ({ a, b }) => { expect(a + b).toBe(3); });
  it.each`
    a | b | expected
    ${1} | ${1} | ${2}
  `('tagged $a + $b', ({ a, b, expected }) => { expect(a + b).toBe(expected); });
  test.each([[1, 2]])('test.each %s', (a, b) => { expect(a + b).toBe(3); });
  it.for([[1, 2]])('for %s', ([a, b]) => { expect(a + b).toBe(3); });
  it.skip('skipped with a body', () => { expect(1 + 1).toBe(2); });
  it.todo('not written yet');
  it.concurrent('concurrent', async () => { expect(1 + 1).toBe(2); });
  it.skipIf(false)('skipIf', () => { expect(1 + 1).toBe(2); });
  it.runIf(true)('runIf', () => { expect(1 + 1).toBe(2); });
  it.fails('inverted', () => { expect(1 + 1).toBe(3); });
  it('timeout as third argument', () => { expect(1 + 1).toBe(2); }, 1000);
  it('options as second argument', { timeout: 1000 }, () => { expect(1 + 1).toBe(2); });
  it.each([1, 2])('value %s', n => { expect(n).toBeGreaterThan(0); });
  it.each([3])('%s', n => { expect(n).toBeGreaterThan(0); });
  it.each(['x'])('a %s', s => { expect(s).toBe('x'); });
  it.each(['y'])('%s b', s => { expect(s).toBe('y'); });
  it.each([10])('percent %d%% done', n => { expect(n).toBe(10); });
});

describe.each([['a'], ['b']])('suite %s', name => {
  it('inner', () => { expect(name.length).toBe(1); });
});

describe('outer', () => {
  describe('inner', () => {
    it('deep', () => { expect(1 + 1).toBe(2); });
  });
});

suite('suite alias', () => {
  it('under suite', () => { expect(1 + 1).toBe(2); });
});

describe.skip('skipped suite', () => {
  it('inside skipped suite', () => { expect(1 + 1).toBe(2); });
});
