"use client";

import { Flame, Sparkles, Split, X } from "lucide-react";
import type { DecisionSearch } from "@/components/council-search/use-decision-search";
import { ChipPopover, DateRangeChip } from "@/components/filter-chips";
import { DateField, Segmented, Select, formatDate } from "@/components/ui";
import { hasShortCommittee, shortCommittee } from "@/lib/committees";
import { cn } from "@/lib/utils";

export const SORTS: { value: string; label: string; sub?: string; icon?: typeof Sparkles }[] = [
  { value: "date_desc", label: "Neueste zuerst" },
  { value: "date_asc", label: "Älteste zuerst" },
  // Wichtigkeit mit Alters-Dämpfung (siehe CouncilStore.search_decisions) —
  // sonst stehen hier nur alte Haushaltsbeschlüsse.
  { value: "importance", label: "Wichtigste zuerst", sub: "Wichtigkeit & Aktualität", icon: Flame },
  { value: "faction", label: "Nach Fraktion" },
];

export const OUTCOME_CHIPS: { value: string; label: string }[] = [
  { value: "", label: "Alle" },
  { value: "accepted", label: "Angenommen" },
  { value: "rejected", label: "Abgelehnt" },
  { value: "postponed", label: "Vertagt" },
];

function FilterField({ label, className, children }: { label: string; className?: string; children: React.ReactNode }) {
  return (
    <div className={className}>
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">{label}</p>
      {children}
    </div>
  );
}

/** Aktiver Filter als entfernbarer Chip (mobile Ansicht). */
export function FilterChip({ label, onClear }: { label: string; onClear: () => void }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-full bg-primary/10 py-1 pl-2.5 pr-1 text-xs font-medium text-primary">
      <span className="truncate">{label}</span>
      <button
        type="button"
        onClick={onClear}
        aria-label={`Filter „${label}“ entfernen`}
        className="rounded-full p-0.5 transition-colors hover:bg-primary/15"
      >
        <X className="h-3 w-3" />
      </button>
    </span>
  );
}

/** The filters in force, each with its words and the way to take it off. */
export function activeFilters(s: DecisionSearch): { key: string; label: string; clear: () => void }[] {
  const { mode, outcome, field, fields, committee, district, location, locationName, dateFrom, dateTo, setUrlParam, setUrlParams } = s;
  return [
    mode !== "all" && {
      key: "mode", label: mode === "vote" ? "Nur Beschlüsse" : "Nur Berichte",
      clear: () => setUrlParams({ cat: "", outcome: mode === "report" ? "" : outcome }),
    },
    outcome && {
      key: "outcome", label: `Ergebnis: ${OUTCOME_CHIPS.find((o) => o.value === outcome)?.label ?? outcome}`,
      clear: () => setUrlParam("outcome", ""),
    },
    field && { key: "field", label: fields.find((f) => f.key === field)?.label ?? field, clear: () => setUrlParam("field", "") },
    committee && { key: "committee", label: shortCommittee(committee), clear: () => setUrlParam("committee", "") },
    district && { key: "district", label: `Ortsbezug: ${district}`, clear: () => setUrlParam("district", "") },
    location && {
      key: "location", label: `Beschlussort: ${locationName}`,
      clear: () => setUrlParams({ location: "", location_name: "" }),
    },
    (dateFrom || dateTo) && {
      key: "date", label: `${dateFrom ? formatDate(dateFrom) : "…"} – ${dateTo ? formatDate(dateTo) : "heute"}`,
      clear: () => setUrlParams({ date_from: "", date_to: "" }),
    },
  ].filter((f): f is { key: string; label: string; clear: () => void } => !!f);
}

/** The segments are 32 px high; the area they react to is 44. */
const TREFFLAECHE = "[&>button]:after:absolute [&>button]:after:inset-x-0 [&>button]:after:-inset-y-1.5 [&>button]:after:content-['']";

/** Every filter as a form, opened from the search field. */
export function FilterFields({ s, committees, touch = false }: {
  s: DecisionSearch; committees: string[];
  /** The form of the new search: fields of 44 px on the phone, segments so tight
   *  that the four results share a row from 360 px on, two columns from `md` on.
   *  The order is not in it, it stands above the list. Off in the old sheet,
   *  which goes with `suche-vorgaenge`. */
  touch?: boolean;
}) {
  const segmente = touch ? cn(TREFFLAECHE, "[&>button]:px-1 md:w-fit md:[&>button]:px-3") : "overflow-x-auto";
  const hoch = touch ? "h-11 md:h-10" : undefined;
  const {
    mode, outcome, setOutcome, field, fields, committee, setCommittee, districtValue, districtCount,
    primaryPlaces, secondaryPlaces, sort, setSort, dateFrom, dateTo, showSubvotes, setUrlParam, setUrlParams,
  } = s;
  return (
    <div className={touch ? "grid gap-x-4 gap-y-3 md:grid-cols-2 md:gap-y-4" : "space-y-3"}>
      <FilterField label="Art">
        <Segmented
          className={segmente}
          value={mode}
          onChange={(m) => setUrlParams({ cat: m === "all" ? "" : m, outcome: m === "report" ? "" : outcome })}
          options={[
            { value: "all", label: "Alle" },
            { value: "vote", label: "Beschlüsse" },
            { value: "report", label: "Berichte" },
          ]}
        />
      </FilterField>
      {mode !== "report" && (
        <FilterField label="Ergebnis">
          <Segmented
            className={segmente}
            value={outcome}
            onChange={(o) => { setOutcome(o); }}
            options={OUTCOME_CHIPS.map((o) => ({ value: o.value, label: o.label }))}
          />
        </FilterField>
      )}
      <div className={cn("grid grid-cols-1 gap-x-4 gap-y-3", touch ? "md:col-span-2 md:grid-cols-3" : "sm:grid-cols-2 lg:grid-cols-4")}>
        {fields.length > 0 && (
          <FilterField label="Themenfeld">
            <Select className={hoch} value={field} onChange={(e) => setUrlParam("field", e.target.value)}>
              <option value="">Alle Themenfelder</option>
              {fields.map((f) => <option key={f.key} value={f.key}>{f.label} ({f.count})</option>)}
            </Select>
          </FilterField>
        )}
        <FilterField label="Ausschuss">
          <Select className={hoch} value={committee} onChange={(e) => { setCommittee(e.target.value); }}>
            <option value="">Alle Ausschüsse</option>
            {committees.map((c) => <option key={c} value={c} title={c}>{shortCommittee(c)}</option>)}
          </Select>
        </FilterField>
        <FilterField label="Ortsbezug">
          <Select className={hoch} value={districtValue} onChange={(e) => setUrlParam("district", e.target.value)}>
            <option value="">Alle Orte</option>
            <optgroup label="Ortsbereiche">
              {primaryPlaces.map((item) => (
                <option key={item.place_id} value={item.place_id}>{item.name} ({districtCount(item)})</option>
              ))}
            </optgroup>
            {secondaryPlaces.length > 0 && <optgroup label="Quartiere und besondere Gebiete">
              {secondaryPlaces.map((item) => (
                <option key={item.place_id} value={item.place_id}>{item.name} · {item.kind_label} ({districtCount(item)})</option>
              ))}
            </optgroup>}
          </Select>
        </FilterField>
        {!touch && <FilterField label="Sortierung">
          <Select className={hoch} value={sort} onChange={(e) => { setSort(e.target.value); }}>
            {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </Select>
        </FilterField>}
      </div>
      <FilterField label="Zeitraum">
        <div className="grid grid-cols-2 gap-2">
          <DateField className={touch ? "[&>button]:h-11 md:[&>button]:h-10" : undefined} value={dateFrom} onChange={(v) => setUrlParam("date_from", v)} />
          <DateField className={touch ? "[&>button]:h-11 md:[&>button]:h-10" : undefined} value={dateTo} onChange={(v) => setUrlParam("date_to", v)} />
        </div>
      </FilterField>
      {/* Design 23a: Änderungsanträge hängen normal als Kontext am Ursprungs-
          official_text; Rechercheure können sie hier als eigene Treffer einblenden. */}
      <FilterField label="Teilabstimmungen">
        <button
          type="button"
          onClick={() => { setUrlParam("subvotes", showSubvotes ? "" : "1"); }}
          aria-pressed={showSubvotes}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors",
            touch && "min-h-11 md:min-h-10",
            showSubvotes ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground hover:bg-muted",
          )}
        >
          <Split className="h-3.5 w-3.5 -scale-x-100" /> Änderungsanträge einzeln zeigen
        </button>
      </FilterField>
    </div>
  );
}

/** The same filters as a row of chips, from `md` on. Only the old list has it;
 *  it goes with `suche-vorgaenge`. */
export function FilterChipRow({ s, committees }: { s: DecisionSearch; committees: string[] }) {
  const {
    mode, outcome, setOutcome, field, fields, committee, setCommittee, districts, districtValue,
    districtCount, location, locationName, sort, setSort, dateFrom, dateTo, setUrlParam, setUrlParams,
  } = s;
  return (
    <div className="mt-3 hidden flex-wrap items-center gap-2 md:flex">
      {/* Standard ist „Beschlüsse & Berichte" (kein cat-Parameter in der URL);
          wer auf nur Beschlüsse oder nur Berichte eingrenzt, setzt ?cat=vote
          bzw. ?cat=report, und der Chip färbt sich als aktiver Filter. */}
      <ChipPopover
        label="Art"
        clearable={false}
        defaultValue="all"
        value={mode}
        options={[
          { value: "all", label: "Beschlüsse & Berichte" },
          { value: "vote", label: "Nur Beschlüsse" },
          { value: "report", label: "Nur Berichte" },
        ]}
        onChange={(m) => setUrlParams({ cat: m === "all" ? "" : m, outcome: m === "report" ? "" : outcome })}
      />
      {fields.length > 0 && (
        <ChipPopover
          label="Themenfeld"
          value={field}
          display={fields.find((f) => f.key === field)?.label}
          options={fields.map((f) => ({ value: f.key, label: `${f.label} (${f.count})` }))}
          onChange={(v) => setUrlParam("field", v)}
        />
      )}
      {location && (
        <FilterChip label={`Beschlussort: ${locationName}`}
          onClear={() => setUrlParams({ location: "", location_name: "" })} />
      )}
      {districts.length > 0 && (
        <ChipPopover
          label="Ortsbezug"
          value={districtValue}
          options={districts.map((item) => ({
            value: item.place_id, label: `${item.name} (${districtCount(item)})`,
            sub: item.kind === "local_area" ? undefined : item.kind_label,
          }))}
          onChange={(value) => setUrlParam("district", value)}
        />
      )}
      <ChipPopover
        label="Ausschuss"
        value={committee}
        options={committees.map((c) => ({ value: c, label: shortCommittee(c), sub: hasShortCommittee(c) ? c : undefined }))}
        onChange={(v) => { setCommittee(v); }}
      />
      {mode !== "report" && (
        <ChipPopover
          label="Ergebnis"
          value={outcome}
          options={OUTCOME_CHIPS.filter((o) => o.value !== "")}
          onChange={(v) => { setOutcome(v); }}
        />
      )}
      <DateRangeChip from={dateFrom} to={dateTo} onChange={(f, t) => setUrlParams({ date_from: f, date_to: t })} />
      <div className="ml-auto">
        <ChipPopover
          ghost
          clearable={false}
          label="Sortierung"
          value={sort}
          display={SORTS.find((s) => s.value === sort)?.label}
          options={SORTS}
          onChange={(v) => { setSort(v); }}
        />
      </div>
    </div>
  );
}
