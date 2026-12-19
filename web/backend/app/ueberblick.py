"""The admin overview: what stands out, what is waiting, and the week
compared with the weeks before.

Why this exists (Tim, 18./19.12.2026): the admin area showed many numbers of
equal weight, and it was hard to see whether something is wrong or how
Ratslotse is doing. The overview therefore sorts instead of listing:

* **findings** — a rule with a number says "look here" (budget, jobs, mails,
  new error kinds, a jump in visits without a referrer),
* **open items** — things that wait to be worked through,
* **rows** — seven figures per week with the change against the week before,
* **quiet** — every check that found nothing, as one line. What has no
  problem is not shown large.

The rules live here, not in the frontend, so the heartbeat or a later
notification can use the same ones. ``baue`` is pure: the router collects the
inputs (``routers/admin.py::ueberblick``).
"""
from __future__ import annotations

from datetime import date

#: (key, label, unit, which direction is good). Order = order on the page.
ZEILEN: tuple[tuple[str, str, str, str], ...] = (
    ("active_accounts", "Aktive Konten", "count", "up"),
    ("new_accounts", "Neue Konten", "count", "up"),
    ("guest_views", "Seitenaufrufe ohne Konto", "count", "none"),
    ("questions", "Fragen an „Frag den Rat“", "count", "up"),
    ("answers_without_source", "Antworten ohne Quelle", "count", "down"),
    ("mails", "Versandte E-Mails", "count", "none"),
    ("llm_cost", "Modellkosten", "usd", "down"),
)

#: From this share of the monthly budget the model costs are a finding — the
#: same threshold the cost tab turns yellow at (``kern/usage.dashboard``).
BUDGET_AB_PROZENT = 80

_MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember")


def _zahl(wert: float, stellen: int = 0) -> str:
    """German number: 1.234,56."""
    return f"{wert:,.{stellen}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _tag(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}."


def _job_auffaellig(job: dict) -> bool:
    """Failed, overdue, or a step that warned — the rule the jobs tab uses."""
    return job.get("state") in ("error", "stale") or any(
        s.get("status") in ("warn", "error") for s in job.get("steps") or [])


def _befund(key: str, value: str, title: str, detail: str, view: str, **mehr: object) -> dict:
    return {"key": key, "value": value, "title": title, "detail": detail,
            "view": view, "route": None, "route_count": None, **mehr}


def betrieb_befunde(wochen: dict, llm: dict, jobs: list[dict],
                    heute: date) -> tuple[list[dict], list[str]]:
    """The operations rules — budget, cron jobs, mail delivery, new error
    kinds: what they flagged, and the names of those that found nothing.

    Shared by the overview and the operations page, so both say the same.
    """
    befunde: list[dict] = []
    ruhig: list[str] = []

    def befund(key: str, value: str, title: str, detail: str, view: str) -> None:
        befunde.append(_befund(key, value, title, detail, view))

    prozent = int(llm.get("budget_pct") or 0)
    if prozent >= BUDGET_AB_PROZENT:
        befund("llm_budget", f"{prozent} %", "Modellkosten im Monatsbudget",
               f"{_zahl(llm['cost_month'], 2)} $ von {_zahl(llm['budget_monthly'], 0)} $ im "
               f"{_MONATE[heute.month - 1]} · Prognose {_zahl(llm['projected_month'], 2)} $", "llm")
    else:
        ruhig.append("Modellkosten")

    auffaellig = [j for j in jobs if _job_auffaellig(j)]
    if auffaellig:
        namen = ", ".join(str(j.get("label") or j.get("key")) for j in auffaellig[:3])
        befund("jobs", str(len(auffaellig)), "Cron-Jobs mit Auffälligkeiten",
               namen + (f" und {len(auffaellig) - 3} weitere" if len(auffaellig) > 3 else ""), "jobs")
    else:
        ruhig.append("Cron-Jobs")

    if wochen["mails_failed"]:
        befund("mails_failed", str(wochen["mails_failed"]), "Fehlgeschlagene E-Mails",
               "Versandversuche mit Fehler in den letzten 7 Tagen", "emails")
    else:
        ruhig.append("E-Mail-Versand")

    if wochen["new_error_kinds"]:
        befund("errors_new", str(wochen["new_error_kinds"]), "Neue Fehlerarten",
               "Erstmals in den letzten 7 Tagen aufgetreten, noch offen", "fehler")
    else:
        ruhig.append("Fehlerarten")

    return befunde, ruhig


def baue(wochen: dict, kosten_je_tag: list[dict], llm: dict, jobs: list[dict],
         offen: dict[str, int], heute: date | None = None) -> dict:
    """Put the overview together from numbers the router collected.

    ``wochen`` is ``Store.admin_wochen``, ``kosten_je_tag`` is
    ``usage.cost_timeseries`` over the same span, ``llm`` is
    ``usage.dashboard``, ``jobs`` the list of ``GET /admin/jobs`` and
    ``offen`` the counts of the open items.
    """
    heute = heute or date.today()
    enden: list[str] = wochen["week_ends"]
    kosten = {d["date"]: float(d["cost"]) for d in kosten_je_tag}

    def woche_kosten(ende: str) -> float:
        e = date.fromisoformat(ende)
        return round(sum(v for k, v in kosten.items()
                         if 0 <= (e - date.fromisoformat(k)).days <= 6), 4)

    reihen: dict[str, list[float]] = {k: [float(v) for v in werte]
                                      for k, werte in wochen["series"].items()}
    reihen["llm_cost"] = [woche_kosten(e) for e in enden]

    zeilen = []
    for key, label, einheit, gut in ZEILEN:
        werte = reihen[key]
        davor = werte[-5:-1]
        zeilen.append({
            "key": key, "label": label, "unit": einheit, "good": gut, "values": werte,
            "current": werte[-1], "previous": werte[-2],
            "change": round(werte[-1] - werte[-2], 4),
            "mean4": sum(davor) / len(davor) if davor else 0.0,
        })

    befunde, ruhig = betrieb_befunde(wochen, llm, jobs, heute)

    spruenge = sorted(wochen["direct_spikes"], key=lambda s: -s["count"])
    if spruenge:
        s = spruenge[0]
        weitere = [_tag(x["day"]) for x in spruenge[1:]]
        befunde.append(_befund(
            "direct_spike", _zahl(s["count"]), f"Besuche ohne Verweis am {_tag(s['day'])}",
            f"Üblich sind {_zahl(s['usual'])} am Tag"
            + (f" · ebenso am {', '.join(weitere)}" if weitere else ""),
            "reichweite", route=s["route"], route_count=s["route_count"]))
    else:
        ruhig.append("Besuche ohne Verweis")

    punkte = [
        ("feedback", "Ungelesene Rückmeldungen", "feedback"),
        ("errors_open", "Offene Fehlerarten", "fehler"),
        ("place_candidates", "Ortskandidaten", "orte"),
        ("quiz_reported", "Gemeldete Quizfragen", "quiz"),
    ]
    return {
        "week_ends": enden,
        "rows": zeilen,
        "guest_visits": wochen["guest_visits"],
        "single_page_direct": wochen["single_page_direct"],
        "findings": befunde,
        "open_items": [{"key": k, "count": offen[k], "title": t, "view": v}
                       for k, t, v in punkte if offen.get(k)],
        "quiet": ruhig,
    }
