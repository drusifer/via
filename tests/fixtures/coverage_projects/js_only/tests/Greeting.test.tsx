import { describe, it, expect } from 'vitest';
import { h } from '../src/h';
import { Greeting } from '../src/Greeting';

describe('Greeting', () => {
  it('creates an element for the component', () => {
    const node = <Greeting name="Ada" />;
    expect(node.tag).toBe(Greeting);
  });

  it.each(['Ada', 'Grace'])('greets %s', (name) => {
    const fragment = Greeting({ name });
    const span = fragment.children[0] as { children: string[] };
    expect(span.children.join('')).toContain(name);
  });
});
