import { afterEach, beforeAll, beforeEach, describe, it, expect } from 'vitest';

function build() { return { ok: true, name: 'n' }; }
function expectOk(res) { expect(res.ok).toBe(true); }
const expectNamed = (res, name) => { expect(res.name).toBe(name); };

describe('helpers', () => {
  it('function declaration helper', () => { expectOk(build()); });
  it('arrow helper called twice', () => {
    expectNamed(build(), 'n');
    expectNamed(build(), 'n');
  });
  it('unresolved assert-prefixed helper', () => { assertShape(build()); });
});

describe('beforeEach assertions', () => {
  let res;
  beforeEach(() => { res = build(); expect(res).toBeDefined(); });
  it('no own assertion, hook asserts', () => { res.name; });
  it('own plus hook', () => { expect(res.name).toBe('n'); });
  describe('nested', () => {
    it('inherits the parent hook', () => { res.name; });
  });
});

describe('beforeAll shared setup', () => {
  beforeAll(() => { expectOk(build()); });
  it('relies on beforeAll', () => { build(); });
  it('second test shares the same beforeAll', () => { build(); });
});

describe('afterEach assertions', () => {
  afterEach(() => { expect(build().ok).toBe(true); });
  it('verified in afterEach', () => { build(); });
});
