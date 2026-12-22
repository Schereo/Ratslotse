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

/** The sign of a policy field, the same in every block of the page. */
export function FieldIcon({ field, className }: { field: string; className?: string }) {
  const Icon = ICONS[field] ?? Tag;
  return (
    <span aria-hidden className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary", className)}>
      <Icon className="h-4 w-4" />
    </span>
  );
}
