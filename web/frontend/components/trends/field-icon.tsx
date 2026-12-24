import type { CSSProperties } from "react";
import {
  Briefcase, Bus, Cog, Construction, Euro, Globe, GraduationCap, HeartHandshake, Leaf, Shield, Tag, Trophy,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

const ICONS: Record<string, LucideIcon> = {
  verkehr: Bus,
  klima_umwelt: Leaf,
  bauen_wohnen: Construction,
  soziales_gesundheit: HeartHandshake,
  bildung: GraduationCap,
  finanzen: Euro,
  kultur_sport: Trophy,
  wirtschaft: Briefcase,
  sicherheit_ordnung: Shield,
  verwaltung_digital: Cog,
  migration_integration: Globe,
};

/** Gives everything inside the colour of a policy field, as `hsl(var(--field))`.
 *  Without a field (a word like "Kosten") it is the colour of the app. */
export function fieldColour(field: string | null | undefined): CSSProperties {
  return { "--field": field ? `var(--field-${field}, var(--primary))` : "var(--primary)" } as CSSProperties;
}

/** The sign of a policy field, the same in every block of the page. `plain`:
 *  in the colour of the app, where many fields stand below each other. */
export function FieldIcon({ field, plain, className }: { field: string; plain?: boolean; className?: string }) {
  const Icon = ICONS[field] ?? Tag;
  return (
    <span aria-hidden style={fieldColour(plain ? null : field)}
      className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[hsl(var(--field)/0.13)] text-[hsl(var(--field))]", className)}>
      <Icon className="h-4 w-4" />
    </span>
  );
}
