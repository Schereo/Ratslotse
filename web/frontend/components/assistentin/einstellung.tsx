"use client";

import { useEffect, useState } from "react";

import { SettingRow } from "@/components/account/setting-row";
import { Switch } from "@/components/ui";
import { useFeature } from "@/lib/features";
import {
  knopfVersteckt, LOTTI_SICHT_EVENT, setzeKnopfVersteckt,
} from "@/lib/lotti-sichtbar";

/**
 * Schalter „Lotti-Knopf“ im Konto: Er lässt sich ausblenden — auf diesem Gerät.
 *
 * **Warum es ihn gibt.** Ein Element, das dauerhaft über dem Inhalt schwebt,
 * braucht einen sichtbaren Weg, es loszuwerden; sonst ist es kein Angebot,
 * sondern ein Möbelstück. Und weil Lotti danach erreichbar bleibt, nennt die
 * Zeile den anderen Weg ausdrücklich: die Suche.
 *
 * An heißt sichtbar, wie bei jedem anderen Schalter. Bis 12/2026 hieß er
 * „Knopf ausblenden“ und stand auf „an“, wenn etwas fehlte.
 */
export function LottiSwitch() {
  const an = useFeature("lotti-assistentin");
  const [sichtbar, setSichtbar] = useState<boolean | null>(null);

  useEffect(() => {
    const sync = () => setSichtbar(!knopfVersteckt());
    sync();
    window.addEventListener(LOTTI_SICHT_EVENT, sync);
    return () => window.removeEventListener(LOTTI_SICHT_EVENT, sync);
  }, []);

  if (!an || sichtbar === null) return null;

  return (
    <SettingRow title="Lotti-Knopf unten rechts" hint={<>Ohne ihn erreichst du Lotti über die Suche<span className="hidden desk:inline"> (⌘K)</span>.</>}>
      <Switch
        checked={sichtbar}
        onCheckedChange={(v) => { setSichtbar(v); setzeKnopfVersteckt(!v); }}
        aria-label="Lotti-Knopf anzeigen"
      />
    </SettingRow>
  );
}
