/* `next/dynamic` inside the app's embedded notes: one bundle, no chunks —
   the loader resolves at once, and `loading` shows for that moment. */

import { lazy, Suspense, type ComponentType, type ReactNode } from "react";

type Loader<P> = () => Promise<{ default: ComponentType<P> } | ComponentType<P>>;

export default function dynamic<P extends object>(loader: Loader<P>,
  opts: { ssr?: boolean; loading?: () => ReactNode } = {}): ComponentType<P> {
  const Lazy = lazy(async () => {
    const m = await loader();
    return "default" in m ? m : { default: m };
  });
  function Dynamic(props: P) {
    return (
      <Suspense fallback={opts.loading ? opts.loading() : null}>
        <Lazy {...props} />
      </Suspense>
    );
  }
  return Dynamic;
}
