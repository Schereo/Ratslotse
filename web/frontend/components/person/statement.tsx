"use client";

import { useState } from "react";
import { Globe, Mail, Phone } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { KONTAKT_EMAIL } from "@/lib/kontakt";
import { statementMailto, webLabel, type Contact, type Statement } from "@/lib/person-page";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { AKTION_SEKUNDAER, KICKER } from "./bausteine";
import { Formatted } from "./formatted";

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

/** What the person wrote themselves. Dashed, like everything on Ratslotse
 *  that does not come from the council's documents (DESIGNSPRACHE § 4). */
export function OwnWords({ s, name, slug }: { s: Statement; name: string; slug: string }) {
  return (
    <section aria-labelledby="eigene-worte" className="rounded-2xl border border-dashed border-primary/40 bg-card p-5 sm:p-7">
      <h2 id="eigene-worte" className={cn(KICKER, "mb-2")}>In eigenen Worten</h2>
      {s.text && <Formatted text={s.text} />}
      {(s.links.length > 0 || s.contact.length > 0) && (
        <ul aria-label={`Kontakt zu ${name}`} className="mt-4 flex flex-wrap gap-2">
          {s.links.map((href) => (
            <li key={href} className="min-w-0">
              <a href={href} target="_blank" rel="noopener noreferrer nofollow ugc" className={cn(AKTION_SEKUNDAER, "max-w-full [overflow-wrap:anywhere]")}>
                <Globe aria-hidden /> {webLabel(href)}
              </a>
            </li>
          ))}
          {s.contact.length > 0 && <Erreichbar slug={slug} kinds={s.contact} />}
        </ul>
      )}
      <p className="mt-4 text-meta text-muted-foreground">
        Von {name} selbst, Stand {MONATE[Number(s.updated_at.slice(5, 7)) - 1]} {s.updated_at.slice(0, 4)}
      </p>
    </section>
  );
}

const WAS = { email: "E-Mail", phone: "Telefon" } as const;

/** E-mail and phone only on a click: neither the page nor its data carries
 *  them, so a bot that reads pages finds nothing to collect. */
function Erreichbar({ slug, kinds }: { slug: string; kinds: Contact["kind"][] }) {
  const [contacts, setContacts] = useState<Contact[] | null>(null);
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState("");
  const zeigen = async () => {
    setLaeuft(true);
    setFehler("");
    try {
      setContacts((await api.post<ApiAntwort<"/council/person/{slug}/contact", "post">>(`/council/person/${encodeURIComponent(slug)}/contact`)).contacts);
    } catch (e) {
      setFehler(e instanceof ApiError && e.status === 429
        ? "Du hast gerade viele Kontakte abgerufen. Versuch es in einer Stunde noch einmal." : "Konnte nicht geladen werden.");
    } finally {
      setLaeuft(false);
    }
  };
  if (contacts) {
    return contacts.map((c) => (
      <li key={c.value} className="min-w-0">
        <a href={c.kind === "email" ? `mailto:${c.value}` : `tel:${c.value.replace(/[^+\d]/g, "")}`}
          className={cn(AKTION_SEKUNDAER, "max-w-full [overflow-wrap:anywhere]")}>
          {c.kind === "email" ? <Mail aria-hidden /> : <Phone aria-hidden />} {c.value}
        </a>
      </li>
    ));
  }
  return (
    <li>
      <button type="button" onClick={() => void zeigen()} disabled={laeuft} className={AKTION_SEKUNDAER}>
        {kinds.includes("email") ? <Mail aria-hidden /> : <Phone aria-hidden />}
        {laeuft ? "Wird geladen …" : `${kinds.map((k) => WAS[k]).join(" und ")} anzeigen`}
      </button>
      {fehler && <p role="alert" className="mt-1.5 text-sm text-signal-ink">{fehler}</p>}
    </li>
  );
}

/** The note to the person this page is about (Tim, 21.12.2026): a text of
 *  their own and ways to reach them, sent by mail and entered by Tim with
 *  `scripts/person_statement.py`. Worded without the name: some earlier
 *  members are no longer alive. */
export function OwnPageNote({ slug, name, statement }: { slug: string; name: string; statement: Statement | null }) {
  return (
    <aside aria-labelledby="deine-seite" className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 rounded-2xl border border-border bg-muted/60 p-5 sm:px-7 sm:py-6">
      <div className="min-w-0 max-w-[62ch] flex-1 basis-80">
        <h2 id="deine-seite" className="font-display text-lg font-bold text-foreground">Geht es auf dieser Seite um dich?</h2>
        <p className="mt-1 text-hinweis text-muted-foreground">
          {statement
            ? "Schreib mir, wenn sich an deinem Text oder deinen Kontaktdaten etwas ändern soll."
            : "Hier ist Platz für einen eigenen Text und, wenn du magst, für deine Kontaktdaten. Schick mir beides per E-Mail, ich trage es ein. E-Mail und Telefon erscheinen erst auf Klick, damit Bots sie nicht so leicht einsammeln."}
        </p>
        <p className="mt-1 text-hinweis text-muted-foreground">Tim Sigl, {KONTAKT_EMAIL}</p>
      </div>
      <a href={statementMailto(name, slug)} className={AKTION_SEKUNDAER}><Mail aria-hidden /> E-Mail schreiben</a>
    </aside>
  );
}
