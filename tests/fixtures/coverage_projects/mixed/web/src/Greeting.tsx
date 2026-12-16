import { h, Fragment } from './h';

export interface GreetingProps {
  name: string;
  excited?: boolean;
}

export function Greeting({ name, excited }: GreetingProps) {
  return (
    <>
      <span class="greeting">Hello, {name}{excited ? '!' : '.'}</span>
    </>
  );
}
