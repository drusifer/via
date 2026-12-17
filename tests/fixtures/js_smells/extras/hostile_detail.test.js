import { describe, it, expect } from 'vitest';

describe('hostile <img src=x onerror=alert(1)> ${x}', () => {
  it('title with </script><svg onload=1> and bidi ‮ text', () => {
    expect('</script><img src=x onerror=1>‮ ').toBeTruthy();
  });
  it('detail text far longer than any sane display limit, expect("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").toBeTruthy()', () => {
    expect('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa').toBeTruthy();
  });
});
