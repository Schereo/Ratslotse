import type { Metadata } from "next";
import { HaushaltSeite } from "@/components/haushalt/server-seite";
import { STEUERART_VORGABE, steuerartFinden, steuerHref } from "@/lib/haushalt-taxes";
import View from "./view";

type Props = { searchParams: Promise<{ art?: string | string[] }> };

/** Each tax is a page of its own (`?art=grundsteuer`): its name in the title
 *  instead of „Steuer-Steckbrief" six times over, and one canonical address,
 *  however the link spelled the tax. The template of haushalt/layout.tsx adds
 *  the city. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const raw = (await searchParams).art;
  const art = steuerartFinden((Array.isArray(raw) ? raw[0] : raw) ?? STEUERART_VORGABE);
  // Not known here (the view may still find it in its data): no canonical
  // rather than a wrong one.
  if (!art) return {};
  return { title: art.title, alternates: { canonical: steuerHref(art) } };
}

/** For guests the page comes from the server with its data
 *  (components/haushalt/server-seite.tsx, lib/haushalt-ssr.ts). */
export default function Page() {
  return <HaushaltSeite route="/haushalt/steuer"><View /></HaushaltSeite>;
}
