import type { Metadata } from "next";
import { HaushaltHuelle } from "@/components/haushalt/bereich-huelle";

// Das Layout des Haushalts-Bereichs — die Seiten unter /haushalt.
//
// Bis 12/2026 stand hier ein Rechte-Gate (Recht `budget`, davor bis 09/2026
// ein Umgebungs-Gate für dev). Seit Tims Entscheidung vom 04.12.2026 ist der
// Haushalt öffentlich wie Beschlüsse und Sitzungen, auch ohne Konto: Die
// Zahlen sind Veröffentlichungen der Stadt, und der Link aus der App landete
// im Browser sonst vor einer Anmeldung.
//
// Der Bereich lebt INNERHALB von app/(app)/ und erbt damit dessen Layout
// (Navigation, Auth) — anders als die Kommunalwahl, die bewusst außerhalb
// liegt. Hier steht deshalb nur, was alle Seiten des Bereichs teilen.
//
// Seit 12/2026 ein Server-Layout: Es gibt jeder Seite des Bereichs denselben
// Titelzusatz. Ohne ihn hieß ein Suchtreffer „Schulden der Stadt" — welcher
// Stadt, sagte er nicht. Was im Browser geteilt wird, steht in
// components/haushalt/bereich-huelle.tsx.
export const metadata: Metadata = {
  title: { template: "%s · Haushalt der Stadt Oldenburg | Ratslotse", default: "Haushalt der Stadt Oldenburg | Ratslotse" },
};

export default function HaushaltLayout({ children }: { children: React.ReactNode }) {
  return <HaushaltHuelle>{children}</HaushaltHuelle>;
}
