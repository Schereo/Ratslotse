// The four tabs of `/account`. The tab stands in the address (`?bereich=`), so
// a reload, a link and ⌘K land on the same one.

export type AccountSection = "profil" | "benachrichtigungen" | "anmeldung" | "daten";

export const ACCOUNT_SECTIONS: readonly { id: AccountSection; label: string }[] = [
  { id: "profil", label: "Profil" },
  { id: "benachrichtigungen", label: "Benachrichtigungen" },
  { id: "anmeldung", label: "Anmeldung" },
  { id: "daten", label: "Daten" },
];

/** `?zeig=…` comes from the mails and always means a switch under "Meldungen". */
export function accountSection(params: { get(name: string): string | null }): AccountSection {
  if (params.get("zeig")) return "benachrichtigungen";
  const wanted = params.get("bereich");
  return ACCOUNT_SECTIONS.find((s) => s.id === wanted)?.id ?? "profil";
}

export const accountHref = (section: AccountSection) =>
  section === "profil" ? "/account" : `/account?bereich=${section}`;
