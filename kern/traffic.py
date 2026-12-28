"""Where visits come from, and which crawlers read us — as categories only.

**Why.** Since 12/2026 the council pages are open to search engines and AI
agents (robots.txt, sitemap, server rendering). Whether that works shows in
two numbers the page view counter (``kern/seitenaufrufe.py``) cannot give:
how people arrive (Google, Bing, ChatGPT, Perplexity, a link, directly), and
whether the crawlers come at all. Crawlers run no JavaScript, so no
browser-side counter ever sees them — not ours, not Umami.

**Sources.** On the FIRST page of a tab the browser sends the host of the
referrer (never the path) and the value of ``utm_source``. Both are mapped
here onto a fixed category and then dropped: the table ``visit_sources``
holds day, category, page pattern and a count — no host, no address, no
account, no IP. An unknown host becomes ``site_other``, an unknown
``utm_source`` too, so nothing a foreign browser sends can become a row of
its own.

**Crawlers.** The Next.js proxy (``web/frontend/lib/bot-counter.ts``) sees
the user agent of every request to the public pages, robots.txt, the
sitemaps and llms.txt. It forwards only user agents that look like a bot,
summed per minute; this module maps them onto a category and drops the
string. A user agent that matches no category is not counted — a person's
browser never ends up in the table.

Categories and their labels live here and nowhere else; the admin panel
shows the labels it gets from the API.
"""
from __future__ import annotations

import re

# ---- Sources -----------------------------------------------------------------

#: category → German label for the admin panel, in display order.
SOURCES: dict[str, str] = {
    "google": "Google",
    "bing": "Bing",
    "duckduckgo": "DuckDuckGo",
    "ecosia": "Ecosia",
    "search_other": "andere Suchmaschine",
    "chatgpt": "ChatGPT",
    "perplexity": "Perplexity",
    "claude": "Claude",
    "gemini": "Gemini",
    "copilot": "Copilot",
    "ai_other": "anderer KI-Dienst",
    "mail": "E-Mail",
    "social": "soziale Netzwerke",
    "news": "Nachrichtenseite",
    "city": "Stadt Oldenburg",
    "site_other": "andere Website",
    "internal": "Ratslotse selbst",
    "direct": "direkt",
}

#: Visits someone's search brought here — by a search engine or an AI service.
SEARCH_SOURCES = frozenset({"google", "bing", "duckduckgo", "ecosia", "search_other"})
AI_SOURCES = frozenset({"chatgpt", "perplexity", "claude", "gemini", "copilot", "ai_other"})

#: (pattern on the host, category) — first match wins, so the more specific
#: hosts stand first (gemini.google.com before google, copilot before bing).
_HOSTS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p), c) for p, c in (
        (r"(^|\.)ratslotse\.de$", "internal"),
        (r"(^|\.)gemini\.google\.com$|(^|\.)bard\.google\.com$", "gemini"),
        # The portals' search before their mail: suche.web.de is a search,
        # 3c.web.de or navigator.gmx.net is someone's inbox.
        (r"(^|\.)suche\.(web\.de|gmx\.(net|de)|t-online\.de)$", "search_other"),
        (r"(^|\.)mail\.google\.com$|(^|\.)outlook\.(live|office|office365)\.com$|^webmail\."
         r"|(^|\.)mail\.|(^|\.)(web\.de|gmx\.(net|de)|t-online\.de|posteo\.de|mailbox\.org)$", "mail"),
        (r"(^|\.)google\.[a-z.]+$|^google\.[a-z.]+$|(^|\.)googleusercontent\.com$", "google"),
        (r"(^|\.)copilot\.microsoft\.com$|(^|\.)copilot\.cloud\.microsoft$|(^|\.)edgeservices\.bing\.com$", "copilot"),
        (r"(^|\.)bing\.com$", "bing"),
        (r"(^|\.)duckduckgo\.com$", "duckduckgo"),
        (r"(^|\.)ecosia\.org$", "ecosia"),
        (r"(^|\.)(yahoo\.[a-z.]+|qwant\.com|startpage\.com|search\.brave\.com|yandex\.[a-z.]+"
         r"|baidu\.com|metager\.(de|org)|kagi\.com)$", "search_other"),
        (r"(^|\.)chatgpt\.com$|(^|\.)chat\.openai\.com$|(^|\.)openai\.com$", "chatgpt"),
        (r"(^|\.)perplexity\.ai$", "perplexity"),
        (r"(^|\.)claude\.ai$|(^|\.)anthropic\.com$", "claude"),
        (r"(^|\.)(you\.com|phind\.com|chat\.mistral\.ai|poe\.com|meta\.ai|deepseek\.com|grok\.com)$", "ai_other"),
        (r"(^|\.)(facebook\.com|fb\.com|instagram\.com|t\.co|x\.com|twitter\.com|linkedin\.com"
         r"|lnkd\.in|reddit\.com|bsky\.app|threads\.net|youtube\.com|t\.me|telegram\.org"
         r"|whatsapp\.com|xing\.com|mastodon\.social|norden\.social|chaos\.social)$", "social"),
        (r"(^|\.)(nwzonline\.de|ndr\.de|oldenburger-onlinezeitung\.de|weser-kurier\.de"
         r"|o1-oldenburg\.de|oeins\.de)$", "news"),
        (r"(^|\.)oldenburg\.de$", "city"),
    ))

#: ``utm_source`` values that are not host names.
_UTM_WORDS: dict[str, str] = {
    "chatgpt": "chatgpt", "openai": "chatgpt", "perplexity": "perplexity",
    "claude": "claude", "gemini": "gemini", "copilot": "copilot",
    # The short addresses in our own films and in the Instagram profile
    # (web/frontend/next.config.mjs, app/insta): typed in, they carry no referrer. Instagram itself appends
    # `utm_source=ig` to the link of a profile.
    "instagram": "social", "ig": "social",
    "newsletter": "mail", "email": "mail", "mail": "mail",
}


def _host_category(host: str) -> str:
    h = host.strip().lower().rstrip(".")
    if not h or len(h) > 100 or not re.fullmatch(r"[a-z0-9.-]+", h):
        return "site_other"
    for pattern, category in _HOSTS:
        if pattern.search(h):
            return category
    return "site_other"


def classify_source(ref_host: str | None, utm_source: str | None = None,
                    from_mail: bool = False) -> str:
    """One category from ``SOURCES`` — never anything else.

    Order: a link from one of our mails (``?von=``) is ``mail``; then
    ``utm_source``, because ChatGPT and Perplexity often send no referrer
    but always tag the link; then the referrer host; nothing at all is
    ``direct``.
    """
    if from_mail:
        return "mail"
    utm = (utm_source or "").strip().lower()[:60]
    if utm:
        if utm in _UTM_WORDS:
            return _UTM_WORDS[utm]
        if "." in utm:
            return _host_category(utm)
        return "site_other"
    if ref_host and ref_host.strip():
        return _host_category(ref_host)
    return "direct"


# ---- Crawlers ----------------------------------------------------------------

#: group → German label. A group says what the visit is FOR.
BOT_GROUPS: dict[str, str] = {
    "search": "Suchmaschine",
    "ai_search": "KI-Suche (Index)",
    "ai_user": "KI-Agent für eine Person",
    "training": "Trainings-Crawler",
    "preview": "Link-Vorschau",
    "seo": "SEO-Werkzeug",
    # Seit 12/2026: Wer den Atom-Feed (`/feed.xml`) abonniert hat, dessen
    # Reader holt ihn regelmäßig ab — die einzige Spur eines Abos, denn der
    # Feed kennt kein Konto (Wirkungsmessung `beschluesse-feed`).
    "feed": "Feedreader",
    "other": "anderer Bot",
}

#: (substring of the user agent, category, label, group) — first match wins,
#: so ``ChatGPT-User`` stands before ``GPTBot``'s family and the specific
#: Google agents before ``Googlebot``. Substrings, compared case-insensitively.
BOTS: tuple[tuple[str, str, str, str], ...] = (
    # OpenAI
    ("oai-searchbot", "oai_searchbot", "OAI-SearchBot", "ai_search"),
    ("chatgpt-user", "chatgpt_user", "ChatGPT-User", "ai_user"),
    ("gptbot", "gptbot", "GPTBot", "training"),
    # Perplexity
    ("perplexitybot", "perplexitybot", "PerplexityBot", "ai_search"),
    ("perplexity-user", "perplexity_user", "Perplexity-User", "ai_user"),
    # Anthropic
    ("claude-searchbot", "claude_searchbot", "Claude-SearchBot", "ai_search"),
    ("claude-user", "claude_user", "Claude-User", "ai_user"),
    ("claudebot", "claudebot", "ClaudeBot", "training"),
    ("anthropic-ai", "claudebot", "ClaudeBot", "training"),
    # other assistants fetching for a person
    ("mistralai-user", "mistral_user", "MistralAI-User", "ai_user"),
    ("meta-externalfetcher", "meta_user", "Meta (für eine Person)", "ai_user"),
    ("duckassistbot", "duckassist", "DuckAssistBot", "ai_search"),
    ("youbot", "youbot", "YouBot", "ai_search"),
    # training crawlers (robots.txt shuts them out — counted to see whether they listen)
    ("ccbot", "ccbot", "CCBot (Common Crawl)", "training"),
    ("bytespider", "bytespider", "Bytespider", "training"),
    ("amazonbot", "amazonbot", "Amazonbot", "training"),
    ("meta-externalagent", "meta_training", "Meta", "training"),
    ("cohere", "cohere", "Cohere", "training"),
    ("diffbot", "diffbot", "Diffbot", "training"),
    ("ai2bot", "ai2bot", "AI2Bot", "training"),
    ("pangubot", "pangubot", "PanguBot", "training"),
    # feed readers fetching /feed.xml for someone who subscribed
    ("feedly", "feedly", "Feedly", "feed"),
    ("inoreader", "inoreader", "Inoreader", "feed"),
    ("newsblur", "feed_other", "anderer Feedreader", "feed"),
    ("feedbin", "feed_other", "anderer Feedreader", "feed"),
    ("miniflux", "feed_other", "anderer Feedreader", "feed"),
    ("freshrss", "feed_other", "anderer Feedreader", "feed"),
    ("tiny tiny rss", "feed_other", "anderer Feedreader", "feed"),
    ("netnewswire", "feed_other", "anderer Feedreader", "feed"),
    ("theoldreader", "feed_other", "anderer Feedreader", "feed"),
    ("bazqux", "feed_other", "anderer Feedreader", "feed"),
    ("feedfetcher", "feed_other", "anderer Feedreader", "feed"),
    ("simplepie", "feed_other", "anderer Feedreader", "feed"),
    ("rss reader", "feed_other", "anderer Feedreader", "feed"),
    ("feed reader", "feed_other", "anderer Feedreader", "feed"),
    # search engines
    ("googlebot", "googlebot", "Googlebot", "search"),
    ("google-inspectiontool", "googlebot", "Googlebot", "search"),
    ("googleother", "googleother", "GoogleOther", "other"),
    ("bingbot", "bingbot", "Bingbot", "search"),
    ("applebot", "applebot", "Applebot", "search"),
    ("duckduckbot", "duckduckbot", "DuckDuckBot", "search"),
    ("yandex", "yandex", "Yandex", "search"),
    ("baiduspider", "search_other", "andere Suchmaschine", "search"),
    ("petalbot", "search_other", "andere Suchmaschine", "search"),
    ("seznambot", "search_other", "andere Suchmaschine", "search"),
    ("qwantbot", "search_other", "andere Suchmaschine", "search"),
    ("ecosia", "search_other", "andere Suchmaschine", "search"),
    # link previews: someone shared a link
    ("facebookexternalhit", "link_preview", "Link-Vorschau", "preview"),
    ("twitterbot", "link_preview", "Link-Vorschau", "preview"),
    ("slackbot", "link_preview", "Link-Vorschau", "preview"),
    ("linkedinbot", "link_preview", "Link-Vorschau", "preview"),
    ("whatsapp", "link_preview", "Link-Vorschau", "preview"),
    ("telegrambot", "link_preview", "Link-Vorschau", "preview"),
    ("discordbot", "link_preview", "Link-Vorschau", "preview"),
    ("mastodon", "link_preview", "Link-Vorschau", "preview"),
    ("bluesky", "link_preview", "Link-Vorschau", "preview"),
    ("skypeuripreview", "link_preview", "Link-Vorschau", "preview"),
    # SEO tools
    ("ahrefsbot", "seo", "SEO-Werkzeug", "seo"),
    ("semrushbot", "seo", "SEO-Werkzeug", "seo"),
    ("mj12bot", "seo", "SEO-Werkzeug", "seo"),
    ("dotbot", "seo", "SEO-Werkzeug", "seo"),
    ("dataforseobot", "seo", "SEO-Werkzeug", "seo"),
    ("blexbot", "seo", "SEO-Werkzeug", "seo"),
    ("serpstatbot", "seo", "SEO-Werkzeug", "seo"),
)

#: Anything else that calls itself a bot. Checked after ``BOTS``.
_GENERIC_BOT = re.compile(r"bot\b|bot/|crawler|spider|slurp", re.I)

#: category → (label, group), derived from ``BOTS`` plus the generic one.
BOT_CATEGORIES: dict[str, tuple[str, str]] = {
    **{c: (label, g) for _, c, label, g in BOTS},
    "other_bot": ("anderer Bot", "other"),
}


#: Browser family → German label (``visit_networks``). Families only, no
#: version and no system: together with the network they must not single
#: anyone out.
BROWSERS: dict[str, str] = {
    "chrome": "Chrome", "safari": "Safari", "firefox": "Firefox", "edge": "Edge",
    "samsung": "Samsung Internet", "opera": "Opera",
    "headless": "ferngesteuerter Browser", "bot": "Bot", "other": "anderer Browser",
}

#: First match wins — nearly every browser also calls itself Chrome or Safari.
_BROWSER_MARKS: tuple[tuple[str, str], ...] = (
    ("headless", "headless"), ("phantomjs", "headless"),
    ("edg/", "edge"), ("edga/", "edge"), ("edgios/", "edge"),
    ("opr/", "opera"), ("samsungbrowser/", "samsung"),
    ("firefox/", "firefox"), ("fxios/", "firefox"),
    ("chrome/", "chrome"), ("crios/", "chrome"), ("safari/", "safari"),
)


def classify_browser(user_agent: str | None) -> str:
    """The browser family, always a key of ``BROWSERS``. The user agent
    itself ends here."""
    if classify_bot(user_agent):
        return "bot"
    ua = (user_agent or "").lower()[:400]
    return next((family for mark, family in _BROWSER_MARKS if mark in ua), "other")


def classify_bot(user_agent: str | None) -> str | None:
    """A category from ``BOT_CATEGORIES``, or ``None`` for anything that is
    not recognisably a bot (and is then not counted at all)."""
    ua = (user_agent or "").lower()[:400]
    if not ua:
        return None
    for needle, category, _, _ in BOTS:
        if needle in ua:
            return category
    return "other_bot" if _GENERIC_BOT.search(ua) else None


#: Libraries and tools that name themselves — no browser somebody reads with.
_TOOL = re.compile(
    r"^$|headless|phantomjs|selenium|puppeteer|playwright|scrapy|curl/|wget|python|aiohttp|httpx|"
    r"node-fetch|axios|undici|go-http-client|okhttp|libwww|java/|ruby|perl|httpclient", re.I)


def is_automated(user_agent: str | None) -> bool:
    """Says of itself that it is a program: a known bot, a library, a browser
    under remote control — or it says nothing. Courtesy, not protection:
    whoever wants to pretend sends another name."""
    return classify_bot(user_agent) is not None or bool(_TOOL.search((user_agent or "").strip()))


#: page kind → German label; what a crawler fetched.
BOT_PAGES: dict[str, str] = {
    "decision": "Beschluss",
    "session": "Sitzung",
    "item": "Tagesordnungspunkt",
    "topic": "Thema",
    "person": "Person",
    "archive": "Ratsarchiv",
    "search": "Suche",
    "budget": "Haushalt",
    "start": "Startseite",
    "sitemap": "Sitemap",
    "robots": "robots.txt",
    "llms": "llms.txt",
    "feed": "Atom-Feed",
    "other": "andere Seite",
}

_BOT_PATHS: dict[str, str] = {
    "/council/decision": "decision", "/council/sitzung": "session",
    "/council/punkt": "item", "/council/thema": "topic", "/": "start",
    "/council/person": "person", "/council/archiv": "archive", "/suche": "search",
    "/robots.txt": "robots", "/sitemap.xml": "sitemap", "/llms.txt": "llms",
    "/feed.xml": "feed",
}


def bot_page(path: str | None) -> str:
    """The page kind of a crawler request — the query is cut off first."""
    p = (path or "/").split("?", 1)[0].split("#", 1)[0]
    if len(p) > 1:
        p = p.rstrip("/")
    if p in _BOT_PATHS:
        return _BOT_PATHS[p]
    if p.startswith("/sitemaps/"):
        return "sitemap"
    if p == "/haushalt" or p.startswith("/haushalt/"):
        return "budget"
    return "other"
