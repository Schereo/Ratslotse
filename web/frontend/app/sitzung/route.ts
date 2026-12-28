import { redirect } from "next/navigation";
import { connection } from "next/server";
import { heuteBerlin } from "@/components/archiv";
import { currentSession } from "@/lib/council-session";
import { loadArchiveSessions } from "@/lib/page-data";
import { archivHref, sitzungHref } from "@/lib/routes";

/** `/sitzung` — the short address of the council session for films and posts:
 *  the next one with an agenda, else the latest. Without an answer of the
 *  backend the council's own page, which lists them all. */
export async function GET(): Promise<never> {
  await connection();
  const session = currentSession((await loadArchiveSessions("Rat", null))?.sessions ?? [], heuteBerlin());
  const page = session ? sitzungHref(session.ksinr) : archivHref({ gremium: "Rat" });
  redirect(`${page}&utm_source=instagram`);
}
