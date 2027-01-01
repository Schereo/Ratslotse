import type { ReactNode } from "react";

/** One setting: what it is on the left, the control on the right. */
export function SettingRow({ title, hint, children }: { title: string; hint?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="min-w-0">
        <p className="text-sm font-medium text-foreground">{title}</p>
        {hint && <p className="text-xs leading-relaxed text-muted-foreground [overflow-wrap:anywhere]">{hint}</p>}
      </div>
      {children && <div className="shrink-0">{children}</div>}
    </div>
  );
}
