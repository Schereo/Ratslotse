/**
 * The answers a budget page hydrates with, in one request
 * (components/haushalt/saat.tsx; why: lib/haushalt-saat.ts).
 *
 * Reads Next's data cache with the same lifetime as the page itself, so the
 * browser gets the state the server rendered. Only public budget endpoints;
 * an address that is not one is a 400, not a silent gap.
 */
import { NextResponse, type NextRequest } from "next/server";
import { BackendUnavailable, fetchPublic } from "@/lib/server-fetch";
import { SAAT_FRISCH, SAAT_MAX, saatPfadErlaubt } from "@/lib/haushalt-saat";

export async function GET(req: NextRequest) {
  const pfade = req.nextUrl.searchParams.getAll("p");
  if (!pfade.length || pfade.length > SAAT_MAX || !pfade.every(saatPfadErlaubt)) {
    return NextResponse.json({ detail: "Nur Adressen des Haushalts." }, { status: 400 });
  }
  const antworten = await Promise.all(pfade.map(async (p) => {
    try {
      return [p, await fetchPublic<unknown>(p, { revalidate: SAAT_FRISCH, timeoutMs: 5000 })] as const;
    } catch (e) {
      // Missing here, the component fetches it itself, as it would without a seed.
      if (e instanceof BackendUnavailable) return [p, null] as const;
      throw e;
    }
  }));
  return NextResponse.json(Object.fromEntries(antworten.filter(([, d]) => d !== null)), {
    headers: {
      // A minute is enough for a reload; longer, and a browser could hydrate
      // a page rendered after a document run with the answers from before it.
      "Cache-Control": "public, max-age=60",
      "X-Robots-Tag": "noindex",
    },
  });
}
