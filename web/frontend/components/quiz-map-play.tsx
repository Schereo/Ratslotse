"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { MapPin, ArrowRight, RotateCcw } from "lucide-react";
import { Card, Button, toast } from "@/components/ui";
import { Mascot } from "@/components/mascot";
import { ConfettiBurst } from "@/components/confetti";
import { LottiReaction } from "@/components/quiz-play";
import { api } from "@/lib/api";
import { ANSWER_LOST } from "@/lib/quiz-answer";

// Leaflet ist client-only + schwer → erst beim Spielen laden.
const QuizMap = dynamic(() => import("@/components/quiz-map").then((m) => m.QuizMap), {
  ssr: false,
  loading: () => <div className="h-[clamp(340px,55dvh,720px)] w-full animate-pulse rounded-xl bg-skeleton" />,
});

type MapResult = { correct: boolean; points: number };

/** Karten-Quiz: „Wo liegt Ortsbereich X?" — pro Frage die Oldenburg-Karte, der
 *  Nutzer klickt das Gebiet an, danach Auflösung (grün = richtig). */
export function QuizMapPlay({ targets, onExit }: { targets: string[]; onExit: () => void }) {
  const [idx, setIdx] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [result, setResult] = useState<MapResult | null>(null);
  const [points, setPoints] = useState(0);
  const [correct, setCorrect] = useState(0);
  const [done, setDone] = useState(false);

  const target = targets[idx];

  async function pick(name: string) {
    if (result) return;
    setPicked(name);
    try {
      const r = await api.post<{ correct: boolean; target: string; points: number }>(
        "/quiz/map-answer", { target, clicked: name });
      setResult({ correct: r.correct, points: r.points });
      setPoints((p) => p + r.points);
      if (r.correct) setCorrect((c) => c + 1);
    } catch {
      setPicked(null);
      toast.error(ANSWER_LOST, { id: "quiz-answer" });
    }
  }

  function next() {
    if (idx + 1 >= targets.length) { setDone(true); return; }
    setIdx((i) => i + 1);
    setPicked(null);
    setResult(null);
  }

  if (done) {
    const quote = Math.round((correct / targets.length) * 100);
    // Lotti feiert mit bzw. muntert auf — wie im Fragen-Quiz. Ab 90 % tanzt sie.
    const pose = quote >= 80 ? "celebrate" : quote >= 50 ? "wave" : "point";
    const cheer =
      quote >= 90 ? "Sensationell — du kennst Oldenburg wie deine Westentasche!"
      : quote >= 80 ? "Top — du kennst Oldenburgs Ortsbereiche richtig gut!"
      : quote >= 50 ? "Gut! Ein paar Ecken zeige ich dir gern noch."
      : "Macht nichts — beim Erkunden lernt man die Stadt am besten kennen. Ich flieg voraus!";
    return (
      <Card className="relative mx-auto max-w-xl overflow-hidden p-8 text-center">
        {correct > 0 && <ConfettiBurst />}
        <Mascot pose={pose} regung={quote === 100 ? "hebt-pokal" : quote >= 90 ? "klatscht" : undefined} regie="lebhaft" className={"mx-auto h-24 w-24" + (quote >= 90 ? " lotti-dance" : "")} />
        <h2 className="mt-3 text-2xl font-bold text-foreground">{correct} von {targets.length} gefunden</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {points} {points === 1 ? "Punkt" : "Punkte"} · Trefferquote {quote} %
        </p>
        {/* Lottis Zuspruch — als Sprechblase unter ihr. */}
        <p className="mx-auto mt-4 max-w-sm rounded-2xl rounded-tl-sm border border-border bg-muted/40 px-4 py-2.5 text-sm text-foreground">
          {cheer}
        </p>
        <Button onClick={onExit} className="mt-6"><RotateCcw className="!size-4" /> Zur Auswahl</Button>
      </Card>
    );
  }

  return (
    // Breiter als die Fragen-Karten (max-w-xl): Die Karte lebt von Fläche —
    // auf großen Bildschirmen bis 56rem, die Höhe wächst mit dem Viewport.
    <div className="mx-auto max-w-4xl">
      <p className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-primary">
        <MapPin className="h-4 w-4" /> Karten-Quiz
      </p>
      {/* Balken zeigt die AKTUELLE Frage (wie das Label), nicht nur erledigte. */}
      <div className="mb-4 flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-primary transition-[width] duration-300 ease-out-strong"
               style={{ width: `${((idx + 1) / targets.length) * 100}%` }} />
        </div>
        <span className="shrink-0 text-xs font-medium tabular-nums text-muted-foreground">{idx + 1}/{targets.length}</span>
      </div>

      <Card className="p-4">
        <h2 className="text-lg font-semibold leading-snug text-foreground">
          Wo liegt <span className="text-primary">{target}</span>?
        </h2>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {result ? "Grün = richtig." : "Tippe den Ortsbereich auf der Karte an."}
        </p>

        <QuizMap
          className="mt-3 h-[clamp(340px,55dvh,720px)] w-full"
          picked={picked}
          solution={result ? target : null}
          disabled={result !== null}
          onPick={pick}
        />

        {result && (
          <div className="mt-3 rounded-lg border border-border bg-muted/40 p-3">
            <LottiReaction seed={idx} outcome={result.correct ? "right" : "wrong"}>
              {result.correct ? `Richtig! +${result.points}` : "Leider daneben."}
            </LottiReaction>
            {!result.correct && (
              <p className="mt-1 text-sm text-muted-foreground">
                <span className="font-medium text-foreground">{target}</span> ist grün markiert
                {picked ? <> — angetippt hattest du <span className="font-medium text-foreground">{picked}</span>.</> : "."}
              </p>
            )}
          </div>
        )}
      </Card>

      <div className="mt-4 flex justify-end">
        <Button onClick={next} disabled={result === null}>
          {idx + 1 >= targets.length ? "Ergebnis" : "Weiter"} <ArrowRight className="!size-4" />
        </Button>
      </div>
    </div>
  );
}
