export interface VNode {
  tag: unknown;
  props: Record<string, unknown>;
  children: unknown[];
}

export function h(tag: unknown, props: Record<string, unknown> | null, ...children: unknown[]): VNode {
  return { tag, props: props ?? {}, children };
}

export function Fragment(_props: unknown, ...children: unknown[]): unknown[] {
  return children;
}
