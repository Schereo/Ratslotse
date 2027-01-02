"use client";

/** The form for a new topic, with its suggestion for the description and the
 *  offer to split a list into several topics. The state sits in a hook at the
 *  page, so that a half-written topic survives closing the form. */

import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ListChecks, Loader2, Sparkles } from "lucide-react";
import { Button, Input, Textarea, toast } from "@/components/ui";
import type { Described } from "@/components/topic-sheet";
import { api, ApiError } from "@/lib/api";
import { entwurfAbholen, entwurfMelden } from "@/lib/draft";
import { cn } from "@/lib/utils";

export function useTopicForm() {
  const qc = useQueryClient();
  const [formOffen, setFormOffen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [kiText, setKiText] = useState("");
  /** Teile eines Namens, der in Wahrheit eine Aufzählung ist. */
  const [teile, setTeile] = useState<string[]>([]);
  const nameInputRef = useRef<HTMLInputElement>(null);
  /** The name as it stands now, for answers that arrive later. */
  const nameRef = useRef(name);
  nameRef.current = name;
  const descriptionRef = useRef(description);
  descriptionRef.current = description;
  // Signed out in the middle of it (lib/draft.ts): both fields come back.
  useEffect(() => {
    const saved = entwurfAbholen("neues-thema");
    if (!saved) return;
    const [n, d] = JSON.parse(saved) as [string, string];
    setName(n); setDescription(d); setFormOffen(true);
  }, []);
  useEffect(() => entwurfMelden("neues-thema", () => (name.trim() || description.trim() ? JSON.stringify([name, description]) : "")),
    [name, description]);

  const addMutation = useMutation({
    mutationFn: (body: { name: string; description: string }) => api.post("/topics", body),
    onSuccess: (_d, body) => {
      toast.success("Thema hinzugefügt.");
      // A suggestion taken in the meantime leaves the half-written one alone.
      if (body.name === nameRef.current.trim()) {
        setName(""); setDescription(""); setKiText(""); setTeile([]); setFormOffen(false);
      }
      qc.invalidateQueries({ queryKey: ["topics"] });
      qc.invalidateQueries({ queryKey: ["topic-suggestions"] });
    },
    onError: (err: Error) => toast.error(err instanceof ApiError ? err.message : "Konnte Thema nicht anlegen."),
  });

  /* „Beschreibung vorschlagen": Der Text ist es, an dem der Wächter später
     jeden neuen Beschluss misst — er lohnt die Mühe, und niemand muss ihn aus
     dem Nichts formulieren. Derselbe Endpunkt wie im Bearbeiten-Blatt. */
  const beschreibungMutation = useMutation({
    mutationFn: ({ asked }: { asked: string; before: string }) => api.post<Described>("/topics/describe", { name: asked }),
    onSuccess: (d, { asked, before }) => {
      // The answer belongs to the name it was asked for. Cancelled, saved or
      // renamed in the meantime: neither its text nor its parts fit any more.
      if (asked !== nameRef.current.trim()) return;
      // Eine Liste in einem Feld: Das Produkt nahm sie bisher stillschweigend
      // an. Sieben Stadtteile in einem Thema ergaben elf Treffer mit durchweg
      // negativer Relevanz — als sieben Themen wäre es je Stadtteil eine
      // saubere Meldung gewesen.
      setTeile(d.parts ?? []);
      if (d.verdict === "ungeeignet") {
        setKiText(d.reason || "Das sieht nicht nach einem Thema des Oldenburger Stadtrats aus.");
        return;
      }
      // Out of a question the server made the name of its subject.
      if (d.name) setName(d.name);
      // Written by hand while the suggestion was on its way: that one stays.
      if (descriptionRef.current !== before) return;
      if (d.description) setDescription(d.description);
      setKiText(d.verdict === "plausibel"
        ? "Zu diesem Thema hat der Rat bisher nichts entschieden — du bekommst Bescheid, sobald es so weit ist."
        : "Vorschlag — kurz prüfen und anpassen.");
    },
    onError: (_err, { asked }) => {
      if (asked !== nameRef.current.trim()) return;
      setKiText("Der Vorschlag konnte nicht erstellt werden. Schreib die Beschreibung selbst.");
    },
  });

  const suggest = (n: string) => {
    setKiText("");
    beschreibungMutation.mutate({ asked: n.trim(), before: description });
  };

  /** Opened with a name, or with the question somebody just asked: fill it in
   *  and write the description right away. */
  const startWith = (text: string) => {
    setFormOffen(true);
    if (!text.trim() || name.trim()) return;
    setName(text);
    setOpenedWith(text);
  };
  // Not from `startWith` itself: callers run it while mounting, and a mutation
  // started there loses its observer in StrictMode (two requests, the button
  // busy for good).
  const [openedWith, setOpenedWith] = useState("");
  useEffect(() => {
    if (!openedWith) return;
    setOpenedWith("");
    suggest(openedWith);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- being opened is the event
  }, [openedWith]);

  const [aufteilenLaeuft, setAufteilenLaeuft] = useState(false);

  /** Aus einer Aufzählung mehrere Themen machen — der Reihe nach, damit der
   *  Server je Teil eine eigene Beschreibung schreiben kann. */
  const aufteilen = async () => {
    setAufteilenLaeuft(true);
    let angelegt = 0;
    try {
      for (const teil of teile) {
        try {
          const d = await api.post<Described>("/topics/describe", { name: teil });
          await api.post("/topics", { name: teil, description: d.description || teil });
          angelegt += 1;
        } catch {
          // Ein Teil, der scheitert, darf die übrigen nicht mitnehmen.
        }
      }
      await qc.invalidateQueries({ queryKey: ["topics"] });
      if (angelegt > 0) {
        setName(""); setDescription(""); setKiText(""); setTeile([]);
        toast.success(angelegt === teile.length
          ? `${angelegt} Themen angelegt`
          : `${angelegt} von ${teile.length} Themen angelegt`);
      } else {
        toast.error("Das ließ sich gerade nicht anlegen.");
      }
    } finally {
      setAufteilenLaeuft(false);
    }
  };

  const anlegen = () => {
    const n = name.trim();
    if (!n || !description.trim()) return;
    const known = qc.getQueryData<{ name: string }[]>(["topics"])?.find((t) => t.name.trim().toLowerCase() === n.toLowerCase());
    if (known) { toast.error(`Das Thema „${known.name}“ hast du schon.`); return; }
    addMutation.mutate({ name: n, description: description.trim() });
  };

  return {
    formOffen, setFormOffen, name, setName, description, setDescription, kiText, setKiText, teile, setTeile,
    nameInputRef, addMutation, beschreibungMutation, suggest, startWith, aufteilenLaeuft, aufteilen, anlegen,
    focusName: () => setTimeout(() => nameInputRef.current?.focus(), 60),
  };
}

export function TopicFormCard({ form, className }: { form: ReturnType<typeof useTopicForm>; className?: string }) {
  const {
    setFormOffen, name, setName, description, setDescription, kiText, setKiText, teile, setTeile,
    nameInputRef, addMutation, beschreibungMutation, suggest, aufteilenLaeuft, aufteilen, anlegen,
  } = form;
  return (
    <div className={cn("rounded-2xl border border-border bg-card p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)]", className)}>
      <form onSubmit={(e) => { e.preventDefault(); anlegen(); }} className="flex flex-col gap-3">
        <Input ref={nameInputRef} autoFocus placeholder="Name (z. B. Radwege)"
          value={name} onChange={(e) => { setName(e.target.value); setTeile([]); }} required />
        <Textarea
          placeholder="Beschreibung — je konkreter, desto besser (z. B. Ausbau und Planung von Radwegen in Oldenburg)"
          value={description} onChange={(e) => { setDescription(e.target.value); setKiText(""); }}
          rows={3} required
        />
        <div className="-mt-1 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            disabled={beschreibungMutation.isPending || !name.trim()}
            onClick={() => suggest(name)}
            className="inline-flex h-[30px] items-center gap-1.5 rounded-full border border-border bg-card px-3 text-[12.5px] font-medium text-foreground transition-colors hover:border-signal/50 hover:bg-signal/[0.04] disabled:opacity-50"
          >
            {beschreibungMutation.isPending
              ? <Loader2 className="h-3 w-3 animate-spin text-signal-ink" />
              : <Sparkles className="h-3 w-3 text-signal-ink" />}
            {beschreibungMutation.isPending ? "Formuliere Vorschlag …" : "Beschreibung vorschlagen"}
          </button>
          {kiText && <span className="text-[10.5px] text-muted-foreground">{kiText}</span>}
        </div>
        {teile.length > 1 && (
          /* Kein Verbot, ein Angebot: Der Cross-Encoder bewertet gegen
             EINEN Text, und eine Aufzählung hat kein Zentrum. Getrennt
             bekommt jeder Teil seine eigene, saubere Meldung. */
          <div className="rounded-[12px] border border-primary/25 bg-primary/[0.04] p-3.5">
            {/* Primär-Tint, nicht Signal-Orange: Das ist ein Angebot des
                Produkts, keine Warnung — und Signal-Orange ist nie eine
                Flächenfarbe (Designsprache § 8). */}
            <div className="flex items-start gap-2.5">
              <ListChecks className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />
              <div className="min-w-0">
                <p className="text-[13px] font-semibold text-foreground">
                  Das sieht nach {teile.length} Themen in einem Feld aus.
                </p>
                <p className="mt-0.5 text-[12.5px] text-muted-foreground">
                  Getrennt bekommst du zu jedem eine eigene Meldung. Zusammen findet Lotti
                  kaum etwas — der Text hat kein Zentrum.
                </p>
              </div>
            </div>
            <ol className="mt-2.5 flex flex-wrap gap-1.5">
              {teile.map((t, i) => (
                <li key={t} className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-card px-2.5 py-1 text-[12px] text-foreground">
                  <span className="font-mono text-[10px] text-muted-foreground">{i + 1}</span>
                  {t}
                </li>
              ))}
            </ol>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button type="button" disabled={aufteilenLaeuft}
                onClick={() => void aufteilen()}
                className="inline-flex h-8 items-center gap-1.5 rounded-[10px] bg-primary px-3 text-[12.5px] font-semibold text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50">
                {aufteilenLaeuft ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> : <Check className="h-3.5 w-3.5" aria-hidden />}
                {aufteilenLaeuft ? "Lege an …" : `Als ${teile.length} Themen anlegen`}
              </button>
              <button type="button" onClick={() => setTeile([])}
                className="rounded-[10px] px-2.5 py-1.5 text-[12.5px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
                Als ein Thema lassen
              </button>
            </div>
          </div>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={addMutation.isPending || !name.trim() || !description.trim()}>
            {addMutation.isPending ? "Hinzufügen…" : "Thema hinzufügen"}
          </Button>
          <Button type="button" variant="secondary"
            onClick={() => { setFormOffen(false); setName(""); setDescription(""); setKiText(""); setTeile([]); }}>
            Abbrechen
          </Button>
        </div>
      </form>
    </div>
  );
}
