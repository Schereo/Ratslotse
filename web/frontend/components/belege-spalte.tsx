"use client";

/** The evidence beside an answer on a topic page (`frag-den-rat-chat.tsx`):
 *  what the answer cites stands there in full, everything else it read is one
 *  row per kind.
 *
 *  Until 22.12.2026 the list of the question page stood here, unfolded: a card
 *  with its own scrollbar next to that of the conversation, and every kind
 *  mixed cited and uncited entries (Tim: „die doppelten Scrollleisten sind
 *  nicht schön“). Below the text, without room beside it, that list stays. */
import { useLayoutEffect, useMemo, useRef, useState } from "react";

import { AnswerBlocks, type AnswerBlock, type AnswerBlockKey } from "@/components/answer-blocks";
import {
  AnlagenBlock, AnlageZeile, DebattenBlock, MehrKnopf, PresseBlock,
  type AnlagenHinweis, type DebattenHinweis, type PresseHinweis,
} from "@/components/qa-bausteine";
import { GefundeneBeschluesse, ZitierterBeschluss } from "@/components/quellen-block";
import { anlageNummer, anlagenBuchstaben, zitatNummern } from "@/lib/qa-belege";
import type { QaSource } from "@/lib/types";

/** Text and evidence share the one scrolling box: the shorter of the two stays
 *  in view while the longer one goes past. An element taller than the box
 *  first goes to its own end, else its last lines could not be reached. */
export function useBleibtStehen<T extends HTMLElement>(aktiv: boolean) {
  const ref = useRef<T | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    const box = el?.closest<HTMLElement>("[role=log]");
    if (!aktiv || !el || !box) return;
    const setze = () => {
      const { paddingTop } = getComputedStyle(box);
      el.style.top = `${Math.min(0, box.clientHeight - 2 * parseFloat(paddingTop) - el.offsetHeight)}px`;
    };
    setze();
    const beobachter = new ResizeObserver(setze);
    beobachter.observe(el);
    beobachter.observe(box);
    return () => { beobachter.disconnect(); el.style.top = ""; };
  }, [aktiv]);
  return ref;
}

/** So many uncited decisions stand there after one tap; the answer to a broad
 *  question read more than fifty. */
const GEFUNDEN_SICHTBAR = 6;

function WeitereBeschluesse({ sources, ankerPrefix }: { sources: QaSource[]; ankerPrefix: string }) {
  const [alle, setAlle] = useState(false);
  const rest = sources.length - GEFUNDEN_SICHTBAR;
  return (
    <div>
      <div className="-mx-1.5 space-y-0.5">
        <GefundeneBeschluesse sources={alle ? sources : sources.slice(0, GEFUNDEN_SICHTBAR)} ankerPrefix={ankerPrefix} />
      </div>
      {rest > 0 && <MehrKnopf offen={alle} anzahl={rest} onClick={() => setAlle((v) => !v)} />}
    </div>
  );
}

export function BelegeSpalte({ text, sources, attachments, debates, press, fertig, zeigt, ankerPrefix }: {
  /** The answer as far as the reader sees it. */
  text: string;
  sources: QaSource[]; attachments: AnlagenHinweis[]; debates: DebattenHinweis[]; press: PresseHinweis[];
  /** The answer stands: only then what it did not cite is known. */
  fertig: boolean;
  /** The mark the reader points at in the text („2“, „a“). */
  zeigt: string | null;
  ankerPrefix: string;
}) {
  const [offen, setOffen] = useState<ReadonlySet<AnswerBlockKey>>(new Set());
  const idToNum = useMemo(() => zitatNummern(text, sources.map((s) => s.id)), [text, sources]);
  const buchstaben = useMemo(() => anlagenBuchstaben(text, attachments), [text, attachments]);
  const zitierte = [...idToNum.keys()].map((id) => sources.find((s) => s.id === id)!);
  const nummeriert = attachments.map((a, i) => ({ a, nr: anlageNummer(a, i) }));
  const belegt = nummeriert.filter(({ nr }) => buchstaben.has(nr))
    .sort((x, y) => buchstaben.get(x.nr)!.localeCompare(buchstaben.get(y.nr)!));
  const weitereAnlagen = nummeriert.filter(({ nr }) => !buchstaben.has(nr)).map(({ a }) => a);
  const weitere = sources.filter((s) => !idToNum.has(s.id));
  const zeilen: AnswerBlock[] = [];
  if (weitere.length > 0) {
    zeilen.push({ key: "sources", label: zitierte.length > 0 ? "Weitere Beschlüsse" : undefined, hint: weitere.length,
      render: () => <WeitereBeschluesse sources={weitere} ankerPrefix={ankerPrefix} /> });
  }
  if (debates.length > 0) zeilen.push({ key: "speeches", hint: debates.length, render: () => <DebattenBlock debates={debates} /> });
  if (weitereAnlagen.length > 0) {
    zeilen.push({ key: "attachments", label: belegt.length > 0 ? "Weitere Anlagen" : undefined, hint: weitereAnlagen.length,
      render: () => <AnlagenBlock attachments={weitereAnlagen} buchstaben={new Map()} ankerPrefix={`${ankerPrefix}-weitere`} /> });
  }
  if (press.length > 0) zeilen.push({ key: "press", hint: `${press.length} · extern`, render: () => <PresseBlock press_releases={press} /> });
  const zitiert = zitierte.length + belegt.length > 0;
  const ref = useBleibtStehen<HTMLDivElement>(true);
  return (
    <div ref={ref} className="sticky min-w-0">
      {zitiert && (
        <ul aria-label="Quellen dieser Antwort" className="-mx-1.5 mb-3 flex flex-col">
          {zitierte.map((s) => {
            const nummer = idToNum.get(s.id);
            return (
              <li key={s.id} className="motion-safe:animate-in motion-safe:fade-in-0">
                <ZitierterBeschluss s={s} nummer={nummer} id={`${ankerPrefix}-${nummer}`} hervor={zeigt === String(nummer)} />
              </li>
            );
          })}
          {belegt.map(({ a, nr }) => {
            const b = buchstaben.get(nr)!;
            return (
              <li key={nr} className="motion-safe:animate-in motion-safe:fade-in-0">
                <AnlageZeile a={a} buchstabe={b} id={`${ankerPrefix}-${b}`} hervor={zeigt === b} />
              </li>
            );
          })}
        </ul>
      )}
      {fertig && (
        <div className="motion-safe:animate-in motion-safe:fade-in-0">
          <AnswerBlocks blocks={zeilen} open={offen} onToggle={(key, auf) => setOffen((alt) => {
            const neu = new Set(alt);
            if (auf) neu.add(key); else neu.delete(key);
            return neu;
          })} />
        </div>
      )}
    </div>
  );
}
