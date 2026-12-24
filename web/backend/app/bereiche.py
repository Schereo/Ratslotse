"""The start pages of four admin areas: usage, quality, content, operations.

Since 12/2026 the admin panel has five areas, and each starts with a page that
answers the area's question before the detail tabs below it do: who uses
Ratslotse and for what, whether the answers hold, what waits for review, and
whether operations run. The same principle as the overview
(``app/ueberblick.py``): what found nothing is named in one small line, not
shown large.

The functions here are pure — the router collects the inputs
(``routers/admin.py``) — so a number on these pages is computed in exactly one
place, and the detail tabs keep their own endpoints.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta

#: Visit sources folded into the groups of the reach card; everything else
#: (other search engines, other websites, social networks …) is "Sonstige".
QUELLEN_GRUPPEN: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("google", "Google", ("google",)),
    ("direct", "Direkt", ("direct",)),
    ("mail", "E-Mail", ("mail",)),
    ("ai", "KI-Dienste", ("chatgpt", "perplexity", "claude", "gemini", "copilot", "ai_other")),
)

#: AI service → (visit source in ``kern/traffic.SOURCES``, crawler category
#: that fetches on behalf of one person in ``kern/traffic.BOTS``). A service
#: shows up as soon as one of the two counted something.
KI_DIENSTE: tuple[tuple[str, str | None, str | None], ...] = (
    ("ChatGPT", "chatgpt", "chatgpt_user"),
    ("Perplexity", "perplexity", "perplexity_user"),
    ("Claude", "claude", "claude_user"),
    ("Gemini", "gemini", None),
    ("Copilot", "copilot", None),
    ("Mistral", None, "mistral_user"),
    ("Meta", None, "meta_user"),
    ("Andere", "ai_other", None),
)

#: The steps of a new account shown on the usage page: cohort stage
#: (``Store.admin_kohorten``) → label. Each counts "n of those who could".
EINSTIEG: tuple[tuple[str, str], ...] = (
    ("setup_fertig", "Abgeschlossene Einrichtung"),
    ("haken", "Themen- oder Gremienabo (24 h)"),
    ("frage", "Erste Frage"),
    ("tag7", "Rückkehr binnen 7 Tagen"),
    ("tag30", "Rückkehr binnen 30 Tagen"),
)

#: Crawlers named on the operations page; the rest is one line.
CRAWLER_OBEN = 4
#: Open error kinds without an occurrence for this long are offered for
#: filing as one group instead of one line each.
FEHLER_ALT_TAGE = 30


#: Topics without a curated page named on the usage page — the candidates for
#: the next one.
WEITERE_THEMEN = 5


def themenseiten(stats: dict, kuratiert: list[tuple[str, str]], namen: Callable[[str], str | None]) -> dict:
    """The topic pages: every curated one with its visits from outside — also
    the ones nobody opened — and the topics without a curated page that were
    opened most.

    ``stats`` is ``Store.topic_page_stats``, ``kuratiert`` the slug and title
    of each curated page, ``namen`` gives the name of any other topic.
    """
    je_thema = {t["topic"]: t for t in stats["topics"]}
    leer = {"visits": 0, "previous": 0 if stats["compared"] else None, "internal": 0,
            "continued": 0, "signup": 0, "sources": []}

    def zeile(slug: str, titel: str) -> dict:
        t = je_thema.get(slug, leer)
        return {"slug": slug, "title": titel, **{k: t[k] for k in leer}}

    seiten = sorted((zeile(slug, titel) for slug, titel in kuratiert),
                    key=lambda z: (-z["visits"], -z["internal"], z["title"]))
    eigene = {slug for slug, _ in kuratiert}
    andere = [t for t in stats["topics"] if t["topic"] not in eigene and t["visits"] + t["internal"]]
    andere.sort(key=lambda t: -(t["visits"] + t["internal"]))
    summe: dict[str, dict] = {}
    for z in seiten:
        for q in z["sources"]:
            summe.setdefault(q["key"], {**q, "n": 0})["n"] += q["n"]
    return {
        "days": stats["days"],
        "since": stats["since"],
        "visits": sum(z["visits"] for z in seiten),
        "sources": sorted(summe.values(), key=lambda q: -q["n"]),
        "pages": seiten,
        "other": [zeile(t["topic"], namen(t["topic"]) or t["topic"]) for t in andere[:WEITERE_THEMEN]],
        "other_topics": len(andere),
        "other_visits": sum(t["visits"] for t in andere),
    }


def nutzung(wochen: dict, kohorten: dict, konten: dict, mails: dict, herkunft: dict,
            themen: dict) -> dict:
    """Usage: accounts per week, the steps of new accounts, activity per
    group, features, mail reasons and reach.

    ``wochen`` is ``Store.admin_wochen``, ``kohorten`` ``Store.admin_kohorten``,
    ``konten`` ``Store.admin_konten_nutzung``, ``mails``
    ``Store.mail_statistik`` and ``herkunft`` ``Store.traffic_stats`` — the
    last three over the same span. ``themen`` comes from ``themenseiten``.
    """
    stufen = {s["key"]: s for s in kohorten["total"]}
    neu = stufen.get("registriert", {}).get("n", 0)

    quellen = {q["source"]: int(q["n"]) for q in herkunft["sources"]}
    gruppen = []
    vergeben: set[str] = set()
    for key, label, teile in QUELLEN_GRUPPEN:
        gruppen.append({"key": key, "label": label, "n": sum(quellen.get(t, 0) for t in teile)})
        vergeben.update(teile)
    gruppen.append({"key": "other", "label": "Sonstige",
                    "n": sum(n for q, n in quellen.items() if q not in vergeben)})

    abrufe = {b["bot"]: int(b["n"]) for b in herkunft["bots"]}
    dienste = []
    for label, quelle, bot in KI_DIENSTE:
        besuche = quellen.get(quelle, 0) if quelle else 0
        fuer_person = abrufe.get(bot, 0) if bot else 0
        if besuche or fuer_person:
            dienste.append({"label": label, "visits": besuche, "fetches": fuer_person})
    dienste.sort(key=lambda d: -(d["visits"] + d["fetches"]))

    return {
        "days": konten["days"],
        "accounts": konten["accounts"],
        "week_ends": wochen["week_ends"],
        "active_per_week": [int(v) for v in wochen["series"]["active_accounts"]],
        "cohort_weeks": kohorten["weeks"],
        "new_accounts": neu,
        "steps": [{"key": k, "label": label, "n": stufen[k]["n"], "eligible": stufen[k]["eligible"]}
                  for k, label in EINSTIEG if k in stufen],
        "levels": konten["levels"],
        "regular_from_days": konten["regular_from_days"],
        "groups": konten["groups"],
        "functions": konten["functions"],
        "mails": int(mails["verschickt"]),
        "mails_failed": int(mails["gescheitert"]),
        "mail_reasons": [{"reason": a["anlass"], "mails": a["mails"], "accounts": a["konten"]}
                         for a in sorted(mails["je_anlass"], key=lambda a: -a["mails"])],
        "visits": int(herkunft["visits"]),
        "page_views": konten["page_views"],
        "sources": gruppen,
        "ai_services": dienste,
        "topic_pages": themen,
        "pages": konten["pages"],
    }


def qualitaet(konten: dict, benchmarks: dict, sackgassen: list[dict], wirkung: dict,
              lotti: dict, mcp: dict, feedback_offen: int, feedback_zuletzt: str | None) -> dict:
    """Quality: answers without a source, benchmark status, questions without
    a sourced answer, measurements, Lotti and agents, feedback.

    ``benchmarks`` is ``kern.benchmarks.overview``; the pipeline status is
    that of its headline benchmark (``ok`` current, ``stale`` outdated,
    ``none`` never measured).
    """
    status = {"ok": 0, "stale": 0, "none": 0}
    for p in benchmarks["pipelines"]:
        status[p["status"] if p["status"] in status else "none"] += 1

    messungen = []
    for m in wirkung["measurements"]:
        erstes = (m.get("results") or [None])[0]
        messungen.append({
            # The catalogue title carries the PR number; the page does not need it.
            "key": m["key"], "title": re.sub(r"\s*\(#\d+\)$", "", m["title"]),
            "review_on": m["review_on"], "due": m["due"],
            "label": erstes["label"] if erstes else None,
            "value": erstes["value"] if erstes else None,
            "base": list(erstes["base"]) if erstes and erstes.get("base") else None,
            "is_share": bool(erstes and erstes["is_share"]),
        })
    messungen.sort(key=lambda m: (not m["due"], m["review_on"] or "9999"))

    aufrufe = lotti["calls"]
    nudge = lotti["nudge"]
    return {
        "days": konten["days"],
        "questions": konten["questions"],
        "accounts_asking": konten["accounts_asking"],
        "answers_without_source": konten["answers_without_source"],
        "accounts_without_source": konten["accounts_without_source"],
        "pipelines": len(benchmarks["pipelines"]),
        "pipelines_current": status["ok"],
        "pipelines_stale": status["stale"],
        "pipelines_unmeasured": status["none"],
        "stale_pipelines": [{"key": p["key"], "title": p["title"]}
                            for p in benchmarks["pipelines"] if p["status"] == "stale"],
        "dead_ends": len(sackgassen),
        "dead_ends_latest": [{"question": s["question"], "created": s["created"]}
                             for s in sackgassen[:5]],
        "measurements": messungen,
        "lotti_questions": int(aufrufe["with_model"]) + int(aufrufe["without_model"]),
        "lotti_nudge_shown": int(nudge["shown"]),
        "lotti_nudge_accepted": int(nudge["accepted"]),
        "agent_searches": int(mcp["searches"]),
        "agent_empty_searches": int(mcp["empty_searches"]),
        "agent_empty_queries": [q["query"] for q in mcp["empty_queries"][:3]],
        "feedback_unread": feedback_offen,
        "feedback_last": feedback_zuletzt,
    }


def betrieb(befunde: list[dict], ruhig: list[str], kosten_je_tag: list[dict],
            fehler_offen: list[dict], herkunft: dict, jetzt: datetime) -> dict:
    """Operations: what the rules flagged, model costs per day, open error
    kinds (recent ones singly, old ones as one group) and crawlers.

    ``befunde``/``ruhig`` come from ``ueberblick.betrieb_befunde`` — the same
    rules as on the overview. ``fehler_offen`` is
    ``Store.request_fehler(nur_offen=True)``, most recent first.
    """
    grenze = (jetzt - timedelta(days=FEHLER_ALT_TAGE)).isoformat(timespec="seconds")
    neu = [f for f in fehler_offen if f["last_seen"] >= grenze]
    alt = [f for f in fehler_offen if f["last_seen"] < grenze]

    nach_name: dict[str, int] = {}
    for b in herkunft["bots"]:
        nach_name[b["label"]] = nach_name.get(b["label"], 0) + int(b["n"])
    crawler = sorted(nach_name.items(), key=lambda p: -p[1])
    oben = [{"label": label, "n": n} for label, n in crawler[:CRAWLER_OBEN]]
    rest = sum(n for _, n in crawler[CRAWLER_OBEN:])
    if rest:
        oben.append({"label": "Sonstige", "n": rest})

    return {
        "generated_at": jetzt.isoformat(timespec="minutes"),
        "findings": befunde,
        "quiet": ruhig,
        "costs": [{"date": d["date"], "cost": round(float(d["cost"]), 4)} for d in kosten_je_tag],
        "errors_open": len(fehler_offen),
        "errors_recent": [{"id": f["id"], "exc_type": f["exc_type"], "source": f["quelle"],
                           "route": f["route"], "count": f["count"], "last_seen": f["last_seen"]}
                          for f in neu],
        "errors_older": len(alt),
        "errors_older_since": min((f["last_seen"] for f in alt), default=None),
        "errors_older_days": FEHLER_ALT_TAGE,
        "crawler_requests": int(herkunft["bot_requests"]),
        "crawlers": oben,
    }
