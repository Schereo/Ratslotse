import type { Metadata } from "next";
import { HaushaltSeite } from "@/components/haushalt/server-seite";
import { bereichAusSlug, bereichHref, bereichUrls } from "@/lib/haushalt-bereich-urls";
import View from "./view";

type Props = { searchParams: Promise<{ name?: string | string[] }> };

async function bereichName(searchParams: Props["searchParams"]): Promise<string> {
  const raw = (await searchParams).name;
  return (Array.isArray(raw) ? raw[0] : raw) ?? "";
}

/** The area's name in the title — „Bereichs-Steckbrief" alone told a search
 *  hit list nothing. The template of haushalt/layout.tsx adds the city. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const b = bereichAusSlug(await bereichName(searchParams));
  // Not known here (the view may still find it in its data): no canonical
  // rather than a wrong one.
  if (!b) return {};
  return {
    title: b.name,
    description: `${b.klartext} Plan und Ist aus dem Haushalt der Stadt Oldenburg.`,
    alternates: { canonical: bereichHref(b) },
  };
}

/** For guests the page comes from the server with its data
 *  (components/haushalt/server-seite.tsx) — including what belongs to the
 *  one area in the address (lib/haushalt-bereich-urls.ts). */
export default async function Page({ searchParams }: Props) {
  const name = await bereichName(searchParams);
  return <HaushaltSeite route="/haushalt/bereich" extra={bereichUrls(name)}><View /></HaushaltSeite>;
}
