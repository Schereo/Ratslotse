/* Joining a shared note from an invite, inside the app — the app opens
   `/notiz-einladung` itself (universal link) and shows this.

   The same two ways as the web page (`app/notiz-einladung/page.tsx`): a LINK
   carries the secret in its fragment (`joinByLink`), an invite by ADDRESS
   waits until a member hands the key over (`acceptInvitation`,
   `joinInvitation`). Unlocking the notes happened in the app before; here the
   data key is already open. Once joined, the app goes to the agenda item or
   decision and opens the note there (`opened`). */

import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import type { Offen } from "@/components/notiz/notiz-schloss";
import { api, ApiError } from "@/lib/api";
import { acceptInvitation, declineInvitation, joinByLink, joinInvitation } from "@/lib/shared-note-invite";
import type { ApiAntwort } from "@/lib/vertrag";
import { emit } from "./bridge";

type LinkInfo = ApiAntwort<"/note-invites/{invite_id}">;
type AdressInfo = ApiAntwort<"/note-invites/address/{invite_id}">;

const KNOPF = "inline-flex h-11 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60";
const KNOPF_LEISE = "inline-flex h-11 items-center rounded-lg px-3 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-60";

function oeffnen(i: Pick<LinkInfo, "target_kind" | "target_key" | "note_id">) {
  emit({ type: "opened", target_kind: i.target_kind, target_key: i.target_key, note_id: i.note_id });
}

function Satz({ inviter, title }: { inviter: string; title?: string | null }) {
  return (
    <p className="text-base text-foreground">
      <strong>{inviter}</strong> lädt dich ein, gemeinsam eine Notiz zu {title ? `„${title}“` : "einem Tagesordnungspunkt"} zu schreiben.
    </p>
  );
}

function Hinweis({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-foreground">{children}</p>;
}

export function Einladung({ o, id, secret, address }: { o: Offen; id?: string | null; secret?: string | null; address?: string | null }) {
  if (address) return <AdressEinladung o={o} id={address} />;
  if (!id || !secret) return <Hinweis>Der Link ist unvollständig. Lass ihn dir noch einmal schicken.</Hinweis>;
  return <LinkEinladung o={o} id={id} secret={secret} />;
}

function LinkEinladung({ o, id, secret }: { o: Offen; id: string; secret: string }) {
  const [info, setInfo] = useState<LinkInfo | null | undefined>(undefined);
  const [fehler, setFehler] = useState<string | null>(null);
  const [unbestaetigt, setUnbestaetigt] = useState(false);
  const [laeuft, setLaeuft] = useState(false);

  useEffect(() => {
    let gone = false;
    api.get<LinkInfo>(`/note-invites/${encodeURIComponent(id)}`)
      .then((r) => { if (!gone) setInfo(r); })
      .catch((e) => {
        if (gone) return;
        if (e instanceof ApiError && e.status === 403) { setUnbestaetigt(true); return; }
        setInfo(null);
        setFehler(e instanceof ApiError && e.status === 404 ? null : String(e?.message ?? e));
      });
    return () => { gone = true; };
  }, [id]);

  if (unbestaetigt) return <Hinweis>Bestätige noch deine E-Mail-Adresse. Danach geht es hier weiter.</Hinweis>;
  if (info === undefined) return <p className="text-sm text-muted-foreground" role="status">Lädt …</p>;
  if (info === null) return <Hinweis>{fehler ?? "Diese Einladung gilt nicht mehr."}</Hinweis>;

  const beitreten = async () => {
    setLaeuft(true);
    setFehler(null);
    try {
      if (!await joinByLink(info, secret, o.dk, o.keyVersion)) {
        setFehler("Der Link ist unvollständig oder gehört zu einer anderen Einladung. Lass ihn dir noch einmal schicken.");
        return;
      }
      oeffnen(info);
    } catch (e) {
      setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt.");
    } finally {
      setLaeuft(false);
    }
  };

  return (
    <div className="space-y-4">
      <Satz inviter={info.inviter_name} title={info.target_title} />
      {info.already_member ? (
        <button type="button" className={KNOPF} onClick={() => oeffnen(info)}>Du bist schon dabei — zur Notiz</button>
      ) : (
        <button type="button" className={KNOPF} disabled={laeuft} onClick={() => void beitreten()}>
          {laeuft ? "Tritt bei …" : "Beitreten"}
        </button>
      )}
      {fehler && <p className="text-sm text-destructive" role="alert">{fehler}</p>}
    </div>
  );
}

function AdressEinladung({ o, id }: { o: Offen; id: string }) {
  const [info, setInfo] = useState<AdressInfo | null | undefined>(undefined);
  const [fehler, setFehler] = useState<string | null>(null);
  const [abgelehnt, setAbgelehnt] = useState(false);
  const [laeuft, setLaeuft] = useState(false);
  const holen = useRef<() => void>(() => {});

  useEffect(() => {
    let gone = false;
    holen.current = () => {
      api.get<AdressInfo>(`/note-invites/address/${encodeURIComponent(id)}`)
        .then((r) => { if (!gone) setInfo(r); })
        .catch((e) => {
          if (gone) return;
          setInfo(null);
          setFehler(e instanceof ApiError && e.status === 404 ? null : String(e?.message ?? e));
        });
    };
    holen.current();
    return () => { gone = true; };
  }, [id]);

  // Angenommen, aber noch ohne Schlüssel: nachsehen, bis ein Mitglied ihn übergibt.
  const wartet = Boolean(info?.accepted && !info.grant);
  useEffect(() => {
    if (!wartet) return;
    const t = window.setInterval(() => { if (document.visibilityState === "visible") holen.current(); }, 4000);
    const ende = window.setTimeout(() => window.clearInterval(t), 15 * 60 * 1000);
    return () => { window.clearInterval(t); window.clearTimeout(ende); };
  }, [wartet]);

  const beigetreten = useRef(false);
  useEffect(() => {
    if (!info?.grant || beigetreten.current) return;
    beigetreten.current = true;
    joinInvitation(info, o.dk, o.keyVersion, o.owner)
      .then((n) => (n ? oeffnen({ ...info, note_id: n.id })
        : setFehler("Der Schlüssel ließ sich nicht öffnen. Lass dich noch einmal einladen.")))
      .catch((e) => setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt."));
  }, [info, o]);

  if (abgelehnt) return <Hinweis>Abgelehnt. Die Einladung ist weg.</Hinweis>;
  if (info === undefined) return <p className="text-sm text-muted-foreground" role="status">Lädt …</p>;
  if (info === null) return <Hinweis>{fehler ?? "Diese Einladung gilt nicht mehr."}</Hinweis>;

  const tun = async (fn: () => Promise<void>) => {
    setLaeuft(true);
    setFehler(null);
    try { await fn(); } catch (e) { setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt."); }
    finally { setLaeuft(false); }
  };

  return (
    <div className="space-y-4">
      <Satz inviter={info.inviter_name} title={info.target_title} />
      {info.already_member ? (
        <button type="button" className={KNOPF} onClick={() => oeffnen(info)}>Du bist schon dabei — zur Notiz</button>
      ) : !info.accepted ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={KNOPF} disabled={laeuft}
            onClick={() => void tun(async () => { setInfo(await acceptInvitation(info, o.dk, o.keyVersion)); })}>
            {laeuft ? "Nimmt an …" : "Annehmen"}
          </button>
          <button type="button" className={KNOPF_LEISE} disabled={laeuft}
            onClick={() => void tun(async () => { await declineInvitation(info); setAbgelehnt(true); })}>
            Ablehnen
          </button>
        </div>
      ) : (
        <div role="status">
          <p className="flex items-center gap-2 text-sm font-medium text-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-primary" aria-hidden />
            {info.grant ? "Tritt bei …" : "Angenommen. Gleich geht es weiter."}
          </p>
          {!info.grant && (
            <p className="mt-1 text-meta text-muted-foreground">Sobald jemand aus der Notiz online ist. Du kannst das hier auch schließen.</p>
          )}
        </div>
      )}
      {fehler && <p className="text-sm text-destructive" role="alert">{fehler}</p>}
    </div>
  );
}
