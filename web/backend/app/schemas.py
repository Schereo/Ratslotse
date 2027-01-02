"""Pydantic request/response models."""
from __future__ import annotations

import re
import unicodedata

from typing import TYPE_CHECKING, Literal
from pydantic import BaseModel, EmailStr, Field

from kern import roles as rollen


#: Antwort auf einen leeren Namen — an einer Stelle, weil Registrierung und
#: Konto-Seite dieselbe Regel durchsetzen und dieselben Worte benutzen sollen.
NAME_FEHLT = "Bitte trage deinen Namen ein."

#: Antwort auf einen Namen, der wie eine Adresse oder Telefonnummer aussieht.
NAME_UNZULAESSIG = "Bitte trage einen Namen ein — ohne Web-, E-Mail-Adresse oder Telefonnummer."

# Was in einem Namen nichts zu suchen hat: Adressen, Domains, Telefonnummern
# und Steuerzeichen. Der Anzeigename steht als Anrede in Mails von
# noreply@ratslotse.de — „Moin Konto gesperrt, sofort hier: https://…" oder
# „Moin Support 0441 555 0199" war damit ein Phishing-Text in einer echten,
# signierten Ratslotse-Mail (Prüfungen 10/2026 F15 & F27).
#
# Punkte mit anschließendem Leerzeichen oder am Ende (Titel/Initialen wie
# „Dr. Max Müller", „Prof. Dr. Anna-Lena O'Connor", „Jörg M.", „St. Martin")
# sowie bekannte Titel-/Initial-Abkürzungen ohne Leerzeichen vor einem
# großgeschriebenen Nachnamen („Dr.Müller", „Prof.Schmidt", „St.Pauli",
# „Hans J.Meier") bleiben erlaubt; Domain-ähnliche Folgen (auch mit
# IDNA-Punkten `。`, `．`, `｡` oder Punycode `xn--…`) und Ziffernfolgen wie
# Telefonnummern werden abgewiesen.
#
# ZWNJ (U+200C, z. B. persische Namen) und ZWJ (U+200D, Emoji-Sequenzen)
# bleiben aus der Cf-Sperre ausgenommen; Bidi-Steuerzeichen (U+202E,
# U+2066–U+2069, U+200E/F, Soft Hyphen usw.) bleiben gesperrt.
_ERLAUBTE_FORMATZEICHEN = frozenset({"\u200c", "\u200d"})
_NAME_VERBOTEN = re.compile(r"[/\\@<>:]|www[.。．｡]|\+\s*\d", re.IGNORECASE)
_NAME_PUNKT_LABEL = re.compile(r"([.。．｡])(xn--[a-z0-9]+|[^\W\d_]{2,})", re.IGNORECASE)
_ABKUERZUNG_TITEL = frozenset({"Dr", "Prof", "St"})
# Häufige gTLDs mit >= 4 Buchstaben, die auch nach Titel/Initial nicht als
# Nachname durchgehen sollen (2- und 3-Buchstaben-TLDs sind bereits über die
# Mindestlänge von 4 Zeichen nach dem Punkt ausgeschlossen).
_HAEUFIGE_TLDS = frozenset({
    "bank", "berlin", "blog", "care", "chat", "click", "cloud", "club",
    "cologne", "deal", "deals", "digital", "email", "free", "game", "games",
    "group", "hamburg", "help", "info", "koeln", "life", "link", "live",
    "loan", "mail", "media", "mobi", "money", "name", "news", "online",
    "page", "plus", "press", "ruhr", "shop", "site", "store", "support",
    "team", "tech", "today", "wiki", "work", "world", "zone",
})


def _ist_abkuerzungspunkt(norm: str, punkt_pos: int, nach: str) -> bool:
    if nach.lower().startswith("xn--"):
        return False
    start = punkt_pos
    while start > 0 and norm[start - 1].isalpha():
        start -= 1
    vor = norm[start:punkt_pos]
    if start > 0 and norm[start - 1] not in (" ", "\t", "-", "."):
        return False
    if vor == "Prof" and nach == "Dr":
        ende = punkt_pos + 1 + len(nach)
        return ende == len(norm) or norm[ende] in (".", " ")
    ist_titel = vor in _ABKUERZUNG_TITEL
    ist_initial = len(vor) == 1 and vor.isupper()
    if not (ist_titel or ist_initial):
        return False
    if len(nach) < 4:
        return False
    if not (nach[0].isupper() and any(c.islower() for c in nach[1:])):
        return False
    return nach.lower() not in _HAEUFIGE_TLDS


def name_zulaessig(name: str) -> bool:
    if any(
        unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")
        and c not in _ERLAUBTE_FORMATZEICHEN
        for c in name
    ):
        return False
    norm = unicodedata.normalize("NFKC", name).replace("\u200c", "").replace("\u200d", "")
    if _NAME_VERBOTEN.search(norm):
        return False
    for treffer in _NAME_PUNKT_LABEL.finditer(norm):
        punkt, nach = treffer.group(1), treffer.group(2)
        if punkt != "." or not _ist_abkuerzungspunkt(norm, treffer.start(), nach):
            return False
    if sum(c.isdigit() for c in norm) >= 4:
        return False
    return True


# ---- auth ----
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    #: Anzeigename für die persönliche Ansprache — **Pflicht**, geprüft aber im
    #: Router (s. ``register``) statt hier per ``min_length``: Das Feld bleibt
    #: darum ``str | None``, damit die im Store ausgelieferte App, die es noch
    #: weglässt, unseren deutschen Satz zu sehen bekommt statt einer englischen
    #: Pydantic-Meldung. Apple-Konten entstehen ohne dieses Schema; sie werden
    #: nach der Anmeldung gefragt.
    display_name: str | None = Field(default=None, max_length=60)


# ---- Passkeys (WebAuthn, app/passkeys.py) ----
# Die Felder heißen wie in der Norm (``PublicKeyCredential.toJSON()``), damit
# der Browser sein Ergebnis unverändert schicken kann. Was nicht hier steht —
# vor allem ``clientExtensionResults`` mit dem PRF-Geheimnis der Notizen —
# verwirft Pydantic, bevor es irgendwo ankommt.

_B64URL = r"^[A-Za-z0-9_-]*$"


class PasskeyAttestationResponse(BaseModel):
    clientDataJSON: str = Field(max_length=4096, pattern=_B64URL)
    attestationObject: str = Field(max_length=16384, pattern=_B64URL)
    transports: list[str] = Field(default_factory=list, max_length=8)


class PasskeyRegistration(BaseModel):
    id: str = Field(min_length=16, max_length=1400, pattern=_B64URL)
    rawId: str = Field(min_length=16, max_length=1400, pattern=_B64URL)
    type: Literal["public-key"] = "public-key"
    response: PasskeyAttestationResponse


class PasskeyAssertionResponse(BaseModel):
    clientDataJSON: str = Field(max_length=4096, pattern=_B64URL)
    authenticatorData: str = Field(max_length=4096, pattern=_B64URL)
    signature: str = Field(max_length=2048, pattern=_B64URL)
    userHandle: str | None = Field(default=None, max_length=256, pattern=_B64URL)


class PasskeyAssertion(BaseModel):
    id: str = Field(min_length=16, max_length=1400, pattern=_B64URL)
    rawId: str = Field(min_length=16, max_length=1400, pattern=_B64URL)
    type: Literal["public-key"] = "public-key"
    response: PasskeyAssertionResponse


class PasskeySignupOptionsRequest(BaseModel):
    email: EmailStr
    #: Pflicht wie bei der Registrierung mit Passwort — geprüft im Router.
    display_name: str | None = Field(default=None, max_length=60)


class PasskeySignupRequest(BaseModel):
    credential: PasskeyRegistration
    label: str = Field(default="", max_length=60)


class PasskeyLoginRequest(BaseModel):
    credential: PasskeyAssertion


class PasskeyAddRequest(BaseModel):
    credential: PasskeyRegistration
    #: Ein Name für die Liste im Konto, meist das Gerät („Mac“, „iPhone“).
    label: str = Field(default="", max_length=60)


class MagicLinkRequest(BaseModel):
    """Ein Anmeldelink aus einer Mail (``security.create_magic_token``)."""
    token: str = Field(min_length=20, max_length=800)


class FollowRequest(BaseModel):
    """Follow a topic with nothing but an address (``routers/follow.py``).

    The name is not free text: it has to be one the named page carries, or the
    mail would be a way to send strangers a message of one's own."""
    email: EmailStr
    decision_id: int | None = Field(default=None, ge=1)
    topic_slug: str | None = Field(default=None, max_length=200)
    name: str = Field(min_length=2, max_length=120)


class FollowLinkRequest(BaseModel):
    """The token from the link in the mail."""
    token: str = Field(min_length=20, max_length=2000)


class UnsubscribePreviewRequest(BaseModel):
    """The token from an unsubscribe link in a mail (``kern/unsubscribe.py``)."""
    token: str = Field(min_length=20, max_length=800)


class UnsubscribeRequest(UnsubscribePreviewRequest):
    """``kind``: only the kind of mail the link came with; ``all``: every mail."""
    scope: Literal["kind", "all"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=1)


class VerifyCodeRequest(BaseModel):
    #: Sechs Ziffern; Leerzeichen und Bindestriche aus dem Abtippen sind erlaubt.
    code: str = Field(min_length=1, max_length=20)


#: Die Rolle eines Kontos. Steht als Literal und nicht als ``str``, damit die
#: Aufzählung im Vertrag ankommt — sonst muss jeder Client sie abschreiben,
#: und genau das ist passiert: Das Web führte die Vereinigung von Hand, und
#: sie war unvollständig (``blocked`` fehlte).
#:
#: Die Aufzählung wird aus ``kern.roles`` GERECHNET und nicht abgetippt: Eine
#: neue Rolle dort und ein vergessenes Literal hier hieße, dass der Vertrag
#: einen Wert verschweigt, den die Antwort trägt — und ein Client, der ihn
#: nicht kennt, bricht beim Decodieren ab (die App tut genau das).
#:
#: **Warum die beiden Zweige.** ``Literal[tuple(...)]`` ist eine Aufzählung,
#: die zur LAUFZEIT entsteht — Pydantic baut daraus das richtige Schema, ein
#: Typprüfer kann darin aber nichts lesen (für ihn steht in der eckigen
#: Klammer eine Variable, kein Wert). Er bekommt deshalb ``str``: dieselbe
#: Zusicherung, die er vorher hatte, nur ohne Fehlermeldung an jeder
#: Verwendung. Am Vertrag ändert das nichts, denn ``/openapi.json`` entsteht
#: zur Laufzeit — und ``tests/test_rollen.py::test_vertrag_kennt_genau_die_rollen_und_rechte_der_registry``
#: hält das fest.
if TYPE_CHECKING:
    Rolle = str
else:
    Rolle = Literal[tuple(rollen.ROLE_ORDER)]

#: Ein einzelnes Recht. Rechte sind das, wogegen geprüft wird; Rollen bündeln
#: sie nur. Auch hier: gerechnet, nicht abgetippt.
if TYPE_CHECKING:
    Recht = str
else:
    Recht = Literal[tuple(rollen.PERMISSIONS)]

#: Der Zustand eines Kontos. Die Trennung der beiden Wartezustände ist der
#: Punkt: ``pending`` heißt „E-Mail noch nicht bestätigt" — das Konto wartet
#: auf sich selbst; ``disabled`` heißt „von einem Admin abgeschaltet" — es
#: wartet auf jemand anderen. Bis 09/2026 trugen beide denselben Wert, und die
#: Verwechslung war ausnutzbar (#1240) und für die App sichtbar falsch.
#:
#: ``blocked`` ist ersatzlos weg: Der Wert stand seit jeher hier, geschrieben
#: hat ihn nie eine Zeile Produktivcode. Die Migration in ``kern/store.py``
#: sammelt etwaige Altzeilen nach ``disabled`` ein.
Kontostand = Literal["pending", "active", "disabled"]

#: Wohin Benachrichtigungen gehen — ``off`` heißt: gar nicht.
Zustellweg = Literal["email", "push", "both", "off"]

#: Was aus einem Tagesordnungspunkt geworden ist. Dieselbe Aufzählung wie
#: ``antworten.Beschlussergebnis``; ein Wächter hält beide zusammen.
Beschlussergebnis = Literal["accepted", "rejected", "postponed", "noted", "no_decision", "settled"]


class UserOut(BaseModel):
    # Die Felder unten tragen bewusst KEINEN Vorgabewert mehr. Ein Vorgabewert
    # macht das Feld im Schema optional — obwohl FastAPI es beim Serialisieren
    # immer mitschickt. Der Vertrag sagte damit „darf fehlen" über etwas, das nie
    # fehlt, und die Clients mussten einen Fall behandeln, den es nicht gibt (die
    # App las sie zu Recht als Pflichtfelder, siehe tests/test_ios_vertrag.py).
    # Alle Erzeugungsstellen übergeben sie ohnehin ausdrücklich.
    id: int
    email: str
    # Die STÄRKSTE Rolle. Bleibt Pflichtfeld, weil die im App Store
    # ausgelieferte App sie so decodiert und `isAdmin` daraus ableitet — sie zu
    # entfernen hieße, jede installierte App beim nächsten Release zu zerlegen
    # (der Hebel dagegen wäre APP_MIN_BUILD, und dafür ist das hier zu klein).
    # Neuer Code liest `roles`/`permissions`.
    role: Rolle
    #: Alle Rollen dieses Kontos.
    roles: list[Rolle]
    #: Was dieses Konto DARF — die Vereinigung der Rechte seiner Rollen. Die
    #: Frontends prüfen dagegen und müssen deshalb nicht wissen, welche Rollen
    #: es gibt: Eine neue Rolle wirkt ohne Frontend-Release.
    permissions: list[Recht]
    status: Kontostand
    delivery_channel: Zustellweg
    email_verified: bool
    # Sign in with Apple (RL-1002): verknüpft? Und hat das Konto (noch) ein
    # selbst gesetztes Passwort? Steuert Konto-Chip + Passwort-Karte.
    apple_linked: bool
    has_password: bool
    # Populated only for native-app clients (which send `X-Client: app`) on
    # login/register/verify-email. Web clients authenticate via the httpOnly
    # cookie and leave this null.
    access_token: str | None = None
    display_name: str | None = None
    # Ein SCHWEBENDER Adresswechsel: die Adresse, an die ein Bestätigungslink
    # unterwegs ist (null = keiner). Optional mit Vorgabe, anders als die
    # Pflichtfelder oben — gefüllt wird es nur von `/auth/me` und den beiden
    # Konto-Endpunkten, damit `get_current_user` nicht bei JEDEM Request eine
    # zweite Abfrage fährt. Die im App Store ausgelieferte App kennt den
    # Schlüssel nicht und überliest ihn.
    pending_email: str | None = None
    # Einwilligung „Gespräche merken" (null = nie gefragt). Reist mit dem
    # Konto mit, damit die Frage-Seite beim Öffnen sofort weiß, ob die
    # Erstnutzungs-Karte steht — sonst erscheint sie erst nach der Antwort von
    # /council/conversations und schiebt den halben Bildschirm nach unten
    # (gemessen: ein Sprung mit CLS 0,196 bei 600 ms Antwortzeit).
    saves_conversations: int | None = None


class AppElectionOut(BaseModel):
    """Die Wahl, die gerade ansteht — klein genug für jede Seite.

    Warum hier und nicht nur in ``/api/wahlabend``: Startseite, Heute-Karte
    und Dashboard zeigen einen Countdown, ohne den ganzen Wahlabend zu laden.
    Bis 09/2026 stand der Termin dafür als ``WAHLABEND_BEGINN_UTC`` im
    Frontend — eine Konstante, die ein Deploy braucht und die niemand mit der
    Registry abgleicht.
    """

    slug: str
    short_title: str
    date: str
    #: Wahlschluss mit Zeitzone (ISO).
    polls_close: str
    #: „council" (Sitze) oder „mayor" (Prozente, auch Stichwahl).
    kind: str
    #: Der Pfad, auf dem diese Wahl zu sehen ist.
    path: str
    #: Darf sie gerade laut sein — Hinweis oben auf Heute, Streifen auf der
    #: Startseite? Nur in der Woche vor und drei Tage nach dem Wahlschluss
    #: (``elections.prominent``). Sonst führt nur der dauerhafte Ort
    #: (``/wahlen``) hin. Vorgabe ``False``: Wer das Feld nicht kennt, wirbt
    #: lieber gar nicht als zur falschen Zeit.
    prominent: bool = False
    #: „amtlich" | „vorlaeufig" — aus dem eingefrorenen Stand
    #: (``archive.result_status``). Die Texte behaupten nur dann „kein
    #: amtliches Ergebnis", wenn es keins gibt.
    result_status: str = "vorlaeufig"


class AppConfigOut(BaseModel):
    """Compatibility contract consumed before a native app starts loading data."""

    min_build: int
    note: str | None = None
    #: Die eingeschalteten Feature-Schalter (``kern/roles.py`` ist für Rechte,
    #: ``kern/features.py`` für Reife). Bewusst eine LISTE von Namen und kein
    #: Objekt mit festen Feldern: Ein Schalter kommt und geht, und ein Feld je
    #: Schalter hieße, den Vertrag für jedes Kommen und Gehen neu zu schneiden.
    #:
    #: Voreingestellt leer — eine ältere App, die das Feld nicht kennt, sieht
    #: schlicht nichts Neues, und das ist richtig so.
    features: list[str] = []
    #: Die nächste (oder gerade laufende) Wahl — ``null``, wenn keine mehr
    #: ansteht oder die Registry nicht lesbar ist. Aus demselben Grund
    #: voreingestellt ``None``: Eine ältere App darf das Feld nicht brauchen.
    election: AppElectionOut | None = None


class TopicIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)


class TopicCreateIn(BaseModel):
    """``POST /topics``. With ``describe`` the name is enough: the answer comes
    at once, the description is written from the decisions afterwards — the
    bell on a page has nobody waiting in front of a form."""

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    describe: bool = False


class TopicDescribeIn(BaseModel):
    """RL-U17: Name reicht — die Beschreibung entsteht aus den Beschlüssen.
    ``description`` ist optional und nur dafür da, einen selbst getippten Text
    zusätzlich auf Vagheit prüfen zu lassen. ``name`` may be a whole question
    (as long as one may be in Frag den Rat); its subject becomes the name."""

    name: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=2000)


class TopicSeenIn(BaseModel):
    """Was als gesehen gilt: ohne ``decision_id`` alle Treffer des Themas, mit
    ihr genau dieser eine. Optional, damit ältere App-Versionen, die nur
    ``{}`` senden, weiterhin alles markieren."""

    decision_id: int | None = None


class TopicHitOut(BaseModel):
    """Ein Beschluss-Treffer, wie ihn die Themen-Karte zeigt.

    Bewusst schlank: Titel, Herkunft, Ergebnis. Die Karte listet seit dem
    Umbau vom 28.08.2026 die jüngsten Treffer direkt, statt nur den letzten
    zu nennen — „Meine Themen" soll man durchsehen können, ohne erst jedes
    Thema einzeln zu öffnen.
    """

    id: int
    title: str
    committee: str
    session_date: str
    outcome: Beschlussergebnis | None = None
    # Noch nicht gesehen (dieselbe Menge, die das „n neue"-Abzeichen zählt).
    is_new: bool


class TopicMatterOut(BaseModel):
    """One row of the topic card since 12/2026: a matter with all its stations
    that match the topic. Committee and council decide the same thing within a
    week; as two rows it read like a repetition."""

    #: The last station — that is the page the row opens.
    id: int
    title: str
    session_date: str
    outcome: Beschlussergebnis | None = None
    #: Last station first, each committee once.
    committees: list[str]
    #: The stations nobody has looked at yet (``POST /topics/{id}/seen``).
    new_ids: list[int]


class TopicUpcomingOut(BaseModel):
    """An agenda item of a coming session that matches the topic — "Steht an"
    on the topic card.

    Same source as "n zu deinen Themen" in the session list
    (``council_agenda_matches``). Until 12/2026 "Meine Themen" only knew what
    had been decided; whoever wanted to know whether a topic comes up today
    had to go through every session (Tim, 21.12.2026)."""

    ksinr: int
    item_number: str
    # Shortened like in the weekly preview: the subject, not who filed it.
    title: str
    committee: str
    session_date: str
    # "16:30" — None for a session without a time.
    session_time: str | None = None


class TopicOut(BaseModel):
    id: int
    name: str
    description: str
    created_at: str
    # Schlüssel des kuratierten Stadtthemas, das so heißt (``council.city_topics``),
    # sonst None — daran hängt das Bild auf der Themen-Karte.
    image_key: str | None = None
    # Der Ortsbereich (Stadtteil), der genau so heißt, sonst None. Ein gewählter
    # Stadtteil IST ein Thema (Einrichtungs-Assistent); daran hängt das Ziel von
    # „Mein Viertel" in der Navigation. Bis 11/2026 rechnete das die Navigation
    # selbst und holte dafür auf jeder Seite die ganze Viertel-Übersicht.
    place_id: str | None = None
    decision_count: int = 0
    # True, wenn der Matching-Lauf mehr relevante Beschlüsse gefunden hat, als
    # er speichern durfte. Die Karte schreibt dann „40+" — vorher stand dort
    # eine glatte Endzahl, die in Wahrheit der Deckel war (Tim, 15.08.2026:
    # „warum sind hier überall 25?").
    decision_count_capped: bool = False
    # Wurde für dieses Thema überhaupt schon einmal abgeglichen? Trennt die
    # zwei Nullen, die auf der Karte gleich aussahen: „gerechnet, der Rat hat
    # dazu wirklich nichts entschieden" und „noch nicht gerechnet". Für beides
    # stand dort „Noch keine Treffer — wir melden uns, sobald der Rat dazu
    # entscheidet", und bei einem frisch angelegten Thema war das eine
    # Falschaussage über den Rat (Tim, 28.08.2026: „fühlt sich so an, als wären
    # die Themen erst dann aufgekommen").
    matched: bool = False
    # Jüngster Beschluss-Treffer (RL-701: „letzter Treffer"-Zeile der Themen-Karte)
    last_hit_id: int | None = None
    last_hit_title: str | None = None
    last_hit_date: str | None = None
    unread_count: int = 0
    # Die jüngsten Treffer selbst (neueste zuerst, höchstens fünf) — der Kern
    # des Umbaus vom 28.08.2026: Die Karte trug bisher eine Zahl und einen
    # einzigen Titel, man musste also jedes Thema öffnen, um zu sehen, was
    # drinsteht.
    recent_hits: list[TopicHitOut] = []
    # The same hits grouped by matter (12/2026); the app still reads the plain ones.
    recent_matters: list[TopicMatterOut] = []
    # Agenda items of coming sessions (today included) that match the topic,
    # in the order they come up. Empty when nothing is scheduled.
    upcoming: list[TopicUpcomingOut] = []
    # Treffer des letzten halben Jahres — die zweite Hälfte der Zeile
    # „12 gesamt · 3 in 6 Monaten". Sie sagt, ob ein Thema gerade läuft oder
    # ruht; die Gesamtzahl allein kann beides bedeuten. Bis zum 28.08.2026
    # waren es 30 Tage, was bei fast jedem Thema eine 0 ergab: Die Gremien
    # tagen monatlich, im Sommer gar nicht, und Protokolle kommen mit Verzug.
    hits_6m: int = 0
    # Treffer der letzten zwölf Monate — dasselbe Fenster, in dem der
    # Einrichtungs-Assistent seine Vorschläge zählt. Er zeigt in „Deine Themen"
    # diese Zahl statt der Gesamtzahl seit 2018: Wer den Chip „Digitale
    # Verwaltung 7" anklickte, las oben „23 Beschlüsse" und hielt beides für
    # dieselbe Größe (Tim, 03.09.2026). Auf der Themen-Karte bleibt die
    # Gesamtzahl; dort ist der Bestand die Frage, im Assistenten die Aktualität.
    hits_12m: int = 0


# ---- subscriptions ----
class SubscriptionIn(BaseModel):
    committee_name: str


class EntityAliasIn(BaseModel):
    """Zwei Themen von Hand zusammenführen (Admin)."""
    slug: str
    canonical_slug: str
    reason: str | None = None


class EntityAliasOut(BaseModel):
    """Eine Zusammenführung. ``alias_name`` stammt aus den Roh-Beobachtungen —
    das Thema selbst existiert nach dem Zusammenführen nicht mehr eigenständig."""
    slug: str
    canonical_slug: str
    source: str
    reason: str | None = None
    created_at: str
    alias_name: str | None = None
    canonical_name: str | None = None
    canonical_n: int | None = None


class PlaceReviewIn(BaseModel):
    """Redaktionelles Urteil zu einem automatisch gefundenen Ortsnamen."""
    status: str
    place_id: str | None = None
    name: str | None = None
    kind: str | None = None
    parent_id: str | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    source_url: str | None = None
    quiz_enabled: bool = False
    canonical_place_id: str | None = None
    note: str | None = None


# ---- admin: web users ----
class WebUserOut(BaseModel):
    id: int
    email: str
    role: Rolle
    roles: list[Rolle] = []
    status: Kontostand = "pending"
    email_verified: bool = False
    created_at: str


class RoleUpdate(BaseModel):
    """Alt-Weg: EINE Rolle setzen (ersetzt alle anderen).

    Bleibt, weil die ausgelieferte iOS-App genau das schickt. Neue Clients
    nehmen ``RolesUpdate``.
    """
    role: str


class RolesUpdate(BaseModel):
    """Die Rollen eines Kontos setzen — die ganze Liste, nicht ein Delta.

    Absicht: Ein PUT mit der vollständigen Liste ist idempotent und kann sich
    nicht mit einem parallelen Klick überkreuzen. Ein „füge hinzu"-Endpunkt
    hätte zwei Admins, die gleichzeitig arbeiten, unbemerkt zusammenaddiert.
    """
    roles: list[str] = Field(default_factory=list, max_length=16)


class RoleInfo(BaseModel):
    """Ein Eintrag des Rollen-Katalogs — die Auswahl im Admin-Panel baut sich
    daraus, statt Rollennamen und Beschriftungen abzuschreiben."""
    key: Rolle
    label: str
    description: str
    permissions: list[Recht]
    #: ``False`` für die Standardrolle: Sie hat jedes Konto ohnehin, ein
    #: Kästchen dafür wäre eine Lüge.
    assignable: bool


class StatusUpdate(BaseModel):
    """``active`` oder ``disabled``.

    ``pending`` wird weiter angenommen und als ``disabled`` gelesen: Die im
    App Store ausgelieferte Admin-Ansicht schickt beim „Sperren" genau diesen
    Wert, und ein 400 dort hieße, dass Sperren aus der App nicht mehr geht.
    """
    status: str  # 'active' | 'disabled' (| 'pending' als Alt-Schreibweise)


class LimitsUpdate(BaseModel):
    """Admin-steuerbare Frage-Limits je Konto: Recherchen/Tag (None = Standard,
    0 = unbegrenzt, sonst eigenes Tageslimit) + Rate-Limit-Befreiung."""
    deep_limit: int | None = Field(default=None, ge=0, le=999)
    limits_unlocked: bool = False


class CouncilPersonChoice(BaseModel):
    """The council member an account belongs to (slug of the person page);
    ``None`` = nobody."""
    slug: str | None = Field(default=None, max_length=120)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class ChangeEmailRequest(BaseModel):
    """Adresswechsel verlangt eine frische Bestätigung — wie
    ``DeleteAccountRequest``, und aus demselben Grund: Eine offen liegende
    Sitzung (Laptop im Café, gestohlenes Cookie) darf die Adresse nicht
    wechseln können, sonst übernimmt, wer die Sitzung hat, per „Passwort
    vergessen" gleich das ganze Konto. Konten mit Passwort bestätigen mit dem
    Passwort, Apple-only-Konten mit einem frischen Apple-Identity-Token."""
    new_email: EmailStr
    current_password: str = Field(default="", max_length=128)
    apple_identity_token: str = Field(default="", max_length=4096)
    passkey: PasskeyAssertion | None = None


class DeleteAccountRequest(BaseModel):
    """Konto-Löschung verlangt eine frische Bestätigung — eine (evtl. offen
    liegende) Session allein darf das Konto nicht zerstören können. Konten mit
    Passwort bestätigen mit dem Passwort; Apple-only-Konten mit einem frischen
    Apple-Identity-Token (Re-Auth in der App, RL-1002)."""
    current_password: str = Field(default="", max_length=128)
    apple_identity_token: str = Field(default="", max_length=4096)
    apple_authorization_code: str = Field(default="", max_length=2048)
    #: Konten ohne Passwort bestätigen mit einem Passkey (Challenge aus
    #: ``POST /api/auth/passkey/login/options``).
    passkey: PasskeyAssertion | None = None


# ---- delivery channel ----
class DeliveryUpdate(BaseModel):
    #: ``off`` ist ein vollwertiger Zustellweg: gar nicht. Ohne ihn ließen sich
    #: Benachrichtigungen nur einzeln über die sechs Anlass-Schalter stumm
    #: stellen — sechs Handgriffe für etwas, das eine Person als einen denkt.
    delivery_channel: str = Field(pattern="^(email|both|push|off)$")


class NotifyPrefsIn(BaseModel):
    """Die sechs Anlass-Schalter aus Design 30a/E. Unbekannte Schlüssel wirft
    der Store weg — hier bleibt es bewusst offen, damit ein neu dazugekommener
    Anlass keinen 422 auslöst."""
    prefs: dict[str, bool]


# ---- feedback ----
class FeedbackNotifyIn(BaseModel):
    """Die optionale Zeile, die wir der absendenden Person mitschicken.

    Optional heißt hier wirklich optional: Ohne Text geht die Karte mit dem
    Kernsatz zur jeweiligen Art raus. Die Obergrenze ist dieselbe Größenordnung
    wie beim Feedback selbst — es ist eine Nachricht, kein Newsletter.
    """
    message: str = Field(default="", max_length=2000)


class FeedbackIn(BaseModel):
    kind: str = Field(pattern="^(feature|bug|other)$")
    message: str = Field(min_length=3, max_length=4000)


class SupportIn(BaseModel):
    """Kontaktformular auf /hilfe — bewusst ohne Konto absendbar. Apples
    Richtlinie 1.5 verlangt einen Kontaktweg für *alle* Nutzer; der
    Feedback-Dialog in der App hilft genau dem nicht, der sich nicht anmelden
    kann. Die Adresse ist deshalb Pflicht: ohne sie gibt es keine Antwort."""
    kind: str = Field(pattern="^(konto|bug|feature|other)$")
    email: EmailStr
    message: str = Field(min_length=3, max_length=4000)
    # Honigtopf: für Menschen unsichtbar (off-screen + aria-hidden), einfache
    # Formular-Bots füllen jedes Feld aus. Gefüllt ⇒ still verwerfen.
    website: str = Field(default="", max_length=200)


# ---- onboarding ----
class NewsSeenIn(BaseModel):
    """Welche Release-Karte weggeklickt wurde (``kern/releases.py``).

    Die Version kommt vom Client, weil er die GEZEIGTE meldet und nicht die
    neueste — sonst erledigte ein Wisch ein Release mit, das zwischen Laden
    und Klick erschienen ist. Unbekannte Werte lässt der Store unberührt; hier
    steht nur der Deckel gegen Datenmüll in der Spalte.
    """
    version: str = Field(min_length=1, max_length=20)


class OnboardingUpdate(BaseModel):
    """Fortschritts-Patch: erledigte Schritte (Whitelist im Router) und/oder
    das „Kurs abgeschlossen"-Flag."""
    steps: list[str] = Field(default_factory=list, max_length=16)
    celebrated: bool | None = None


# ---- quiz ----
class QuizAnswerIn(BaseModel):
    question_id: int
    selected_index: int | None = Field(default=None, ge=0, le=3)  # Multiple Choice
    value: float | None = None                                    # Schätzfrage (Slider)
    time_ms: int | None = Field(default=None, ge=0)
    # Reihenfolge-Frage: die vier Antworten in der getippten Reihenfolge.
    order: list[int] | None = Field(default=None, min_length=4, max_length=4)
    # Mit 50:50-Joker beantwortet: halbe Punkte (aufgerundet). Die App
    # schickt das Feld nie und bekommt deshalb immer volle Punkte.
    joker: bool = False


class QuizJokerIn(BaseModel):
    question_id: int


class QuizBlitzIn(BaseModel):
    # 60 Sekunden: mehr als 40 Antworten schafft niemand, der liest.
    correct: int = Field(ge=0, le=40)
    answered: int = Field(ge=0, le=40)


class QuizDuelIn(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=10)
    correct: int = Field(ge=0, le=10)


class QuizDuelDoneIn(BaseModel):
    correct: int = Field(ge=0, le=10)


class QuizRateIn(BaseModel):
    question_id: int
    verdict: str = Field(pattern="^(gut|schlecht)$")
    comment: str | None = Field(default=None, max_length=500)


class QuizDailyIn(BaseModel):
    correct: int = Field(ge=0, le=50)
    total: int = Field(ge=1, le=50)
    points: int = Field(ge=0, le=500)
    # Je Frage richtig/falsch, in Spielreihenfolge — für das Teil-Raster.
    results: list[bool] | None = Field(default=None, max_length=10)


# Eigene Quizfragen (RL-U14): privat je Konto. Multiple-Choice (2–4 Antworten)
# ODER Schätzfrage (category "estimation": Zahl + Slider-Bereich statt Optionen).
class UserQuizQuestionIn(BaseModel):
    question: str = Field(min_length=5, max_length=300)
    options: list[str] = Field(default_factory=list, max_length=4)
    correct_index: int = Field(default=0, ge=0, le=3)
    district: str | None = Field(default=None, max_length=60)
    category: str = Field(max_length=30)
    explanation: str | None = Field(default=None, max_length=500)
    # Schätzfrage: richtige Zahl, Einheit und (optionale) Slider-Grenzen.
    answer_value: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    range_min: float | None = None
    range_max: float | None = None


class UserQuizAnswerIn(BaseModel):
    question_id: int
    selected_index: int | None = Field(default=None, ge=0, le=3)  # Multiple Choice
    value: float | None = None                                    # Schätzfrage (Slider)


class QuizPinIn(BaseModel):
    slug: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class QuizMapIn(BaseModel):
    target: str = Field(min_length=1, max_length=60)   # gefragter Stadtteil
    clicked: str = Field(min_length=1, max_length=60)   # angeklickter Stadtteil


# ---- push notifications (native app) ----
class PushRegisterRequest(BaseModel):
    token: str = Field(min_length=1, max_length=512)
    platform: str = Field(pattern="^(ios|android)$")


class PushUnregisterRequest(BaseModel):
    token: str = Field(min_length=1, max_length=512)


class OnboardingChips(BaseModel):
    """Was der Einrichtungs-Assistent angeboten hat und was angeklickt wurde.

    Nur Chip-Kennungen, keine Namen: ``city_topic:<key>`` für die kuratierten
    Stadtthemen, sonst die Arten ``district``, ``district_suggestion`` und ``own``.
    Der Server wirft alles andere weg (Positivliste in ``routers/onboarding.py``).
    """
    gezeigt: list[str] = Field(default_factory=list, max_length=60)
    gewaehlt: list[str] = Field(default_factory=list, max_length=60)


class TourUpdate(BaseModel):
    """Was mit Lottis Tour-Einladung passiert ist.

    Drei Stationen, drei Zähler: ``eingeladen`` (die Einladung stand da),
    ``gestartet`` (jemand hat ja gesagt), ``beendet`` (die Tour lief durch).
    Ohne sie war die Einladung ein blinder Fleck — sie lebt vollständig im
    ``localStorage``, und ob sie jemand annimmt, stand nirgends. Die Frage ist
    seit 09/2026 offen und dieselbe wie bei der KI-Frage: Wird der Moment nach
    der Einrichtung überhaupt benutzt?
    """
    stand: str = Field(pattern="^(eingeladen|gestartet|beendet)$")


class SetupUpdate(BaseModel):
    """Design 26a: erreichter Schritt des Einrichtungs-Assistenten (0–4).

    VIER, nicht drei: Der Browser hat seit 09/2026 einen eigenen
    Stadtteil-Schritt — 1 Gremien, 2 Stadtteil, 3 Themen, 4 Mitteilungen. Bis
    03.09.2026 stand hier ``le=3``, während der Router bereits auf 4 klemmte
    und sein Kommentar die Vier erklärte. Der Browser meldete seinen letzten
    Schritt deshalb mit 422 zurück — und verschluckte den Fehler, weil er die
    Meldung als „fire and forget" abschickt.

    Die App kennt weiter drei Schritte und schickt nie mehr als 3; beim Lesen
    klemmt sie selbst auf 3 (``AppModel.synchronizeOnboarding``). Eine
    gespeicherte 4 ist für sie also ungefährlich.
    """

    step: int = Field(ge=0, le=4)
    done: bool = False


class TopicEntryIn(BaseModel):
    """A visit that started on a topic page: the topic and what the first page
    of the tab reported about its source (see ``PageViewIn``)."""
    topic: str = Field(max_length=120)
    ref_host: str | None = Field(default=None, max_length=100)
    utm: str | None = Field(default=None, max_length=60)
    mail: bool = False


class PageViewIn(BaseModel):
    """Ein Seitenaufruf, gemeldet vom Browser.

    Absichtlich winzig. Was NICHT drinsteht — Query, Referrer, User-Agent,
    Kennung — ist der Punkt der ganzen Übung; die Begründung je Feld steht in
    ``kern/seitenaufrufe.py``. Der Server prüft ``route`` zusätzlich gegen eine
    Positivliste: Alles Unbekannte wird zu ``/andere``, nicht gespeichert wie
    geschickt.
    """
    #: Pfad OHNE Query. Wird serverseitig auf ein bekanntes Muster abgebildet.
    route: str = Field(default="/", max_length=200)
    #: web | ios | android | app — alles andere wird zu ``web``.
    client: str = Field(default="web", max_length=20)
    #: Erster Aufruf in diesem Browser-Tab? Zählt gegen ``sessions``.
    first: bool = False
    #: War jemand angemeldet? Kommt vom Client, damit der Server für die
    #: Zählung **kein Konto auflösen muss** — die Meldung geht bewusst ohne
    #: Cookie raus. Ein Client, der hier lügt, verschiebt eine grobe Statistik
    #: und sonst nichts; dafür berührt die Zählung nie eine Kontokennung.
    logged_in: bool = False
    #: Kam der Aufruf aus einer E-Mail? Dann steht hier deren Anlass — der
    #: Wert aus ``?von=…``, den ``kern/mail_links.py`` in jeden Mail-Link
    #: schreibt. Er ist für alle Empfänger*innen derselben Mailsorte gleich
    #: und damit kein Erkennungsmerkmal; der Server prüft ihn zusätzlich gegen
    #: ``MAIL_ANLAESSE``. Das ist die **einzige** Ausnahme von „keine Query":
    #: Ohne sie ist nicht zu beantworten, ob die Mails jemanden zurückholen.
    von: str | None = Field(default=None, max_length=40)
    #: Only on the first page of a tab: the HOST of the referrer, never its
    #: path. The server maps it onto a category (``kern/traffic.py``) and keeps
    #: only that — the host itself is never stored.
    ref_host: str | None = Field(default=None, max_length=100)
    #: Only on the first page of a tab: the value of ``utm_source`` (ChatGPT and
    #: Perplexity tag their links with it and often send no referrer). Mapped
    #: like ``ref_host``, never stored.
    utm: str | None = Field(default=None, max_length=60)
    #: How the tab started: ``direct`` (no referrer, no campaign tag, no mail
    #: link) or ``other``. Sent with the first page of a tab and once more with
    #: its second page — a yes/no the browser keeps in ``sessionStorage``, so
    #: the server can count visits that went on without recognising anyone.
    entry: str | None = Field(default=None, max_length=10)
    #: This is the second, different page of the tab. Counted once per tab.
    second: bool = False
    #: Only with ``second``: was someone signed in when the tab started? The
    #: second page is counted in the row its first page was counted in.
    entry_logged_in: bool = False
    #: Only on ``/council/thema`` and only without an account: the slug of the
    #: topic. Kept when a topic of that slug exists, otherwise dropped.
    topic: str | None = Field(default=None, max_length=120)
    #: The tab started on a topic page without an account: which one and how
    #: it was reached. Sent with the second page of the tab and with the
    #: registration page, never stored as such.
    topic_entry: TopicEntryIn | None = None


class BotHitIn(BaseModel):
    """Crawler requests the Next.js proxy saw, summed per user agent and path."""
    ua: str = Field(max_length=400)
    path: str = Field(max_length=200)
    n: int = Field(ge=1, le=100_000)


class BotHitsIn(BaseModel):
    """A batch from the Next.js proxy (``web/frontend/lib/bot-counter.ts``)."""
    hits: list[BotHitIn] = Field(default_factory=list, max_length=500)


class ActivityPageIn(BaseModel):
    """Ein Seitenwechsel eines angemeldeten Kontos — für die Bereiche je Konto.

    Getrennt von ``PageViewIn``: Der Seitenaufruf bleibt anonym und schaut in
    kein Token. Hier ist das Konto der Punkt; gespeichert wird aber nur der
    BEREICH, auf den ``kern/activity_areas.py`` den Pfad abbildet.
    """
    #: Pfad wie beim Seitenaufruf; die Query fällt serverseitig weg.
    route: str = Field(default="/", max_length=200)
    #: Set when the account arrived through a link in one of our mails: the
    #: reason from ``?von=…`` (``kern/mail_links.py``). Counted per account and
    #: day as ``mail:<anlass>`` since 12/2026 — the kind of mail, never the
    #: single mail or link. Checked against ``MAIL_ANLAESSE`` on the server.
    von: str | None = Field(default=None, max_length=40)


class ActivityEventIn(BaseModel):
    """Eine Handlung in der Oberfläche, die sonst keinen Endpunkt aufruft.

    Das Öffnen der Befehlspalette ist so eine: Ohne Zähler ließe sich „benutzt
    die überhaupt jemand?" nicht beantworten. Nur der Name der Handlung, aus
    der Positivliste ``UI_EVENTS`` — keine Seite, keine Eingabe.
    """
    kind: str = Field(max_length=40)


class ClientErrorIn(BaseModel):
    """Eine Fehlermeldung aus dem Browser.

    Alle Felder sind großzügig begrenzt und werden serverseitig NOCHMALS
    gekürzt und maskiert (``kern/fehler.py``): Das Schema hält die Nutzlast
    klein, die Säuberung hält Persönliches heraus. Beides ist nötig — das
    Schema allein ließe eine Adresse durch, die Säuberung allein ein Megabyte.
    """
    name: str = Field(default="Error", max_length=100)
    message: str = Field(default="", max_length=1000)
    stack: str = Field(default="", max_length=4000)
    #: Der Pfad OHNE Query — die Query kann Suchbegriffe tragen.
    route: str = Field(default="", max_length=200)


# ---- Tippspiel (docs/plan-tippspiel-ratswahl.md) ----
#
# Bewusst locker gehalten (nur Länge/Typ) — die eigentliche Prüfung (Name
# getrimmt und ohne Zeilenumbruch, Sitze summieren auf 52, OB-Prozente auf
# höchstens 100) läuft im Router mit einem deutschen Satz statt einer
# Pydantic-Meldung; dieselbe Aufteilung wie bei ``RegisterRequest.display_name``.

class PredictionJoinIn(BaseModel):
    """``POST /api/tipp`` legt an ODER aktualisiert — beides derselbe Endpunkt
    (ohne Cookie: Beitritt, ``name`` Pflicht; mit gültigem Cookie: nur der
    Tipp wird aktualisiert, ``name`` bleibt unbeachtet — umbenennen kann nur
    der Admin, s. 1h). ``seats``/``mayor`` fehlen beim ersten Anruf aus 1c oft
    noch (die Namenseingabe kommt vor dem Tippformular); erst wenn beides da
    ist, wird ein Tipp gespeichert."""
    name: str | None = Field(default=None, min_length=2, max_length=30)
    #: Parteizugehörigkeit, freiwillig — nur beim Beitritt gelesen (wie
    #: ``name``; später ändert sie nur der Admin). Ein Listen-Slug aus
    #: ``PredictionGame.party_options``; ``None`` = keine Angabe.
    party: str | None = Field(default=None, max_length=40)
    seats: dict[str, int] | None = None
    #: ``None`` = die OB-Wahl bewusst nicht mitgetippt (kein Abzug dafür).
    mayor: dict[str, float] | None = None
    #: Getippte Wahlbeteiligung in Prozent; ``None`` = nicht mitgetippt.
    turnout: float | None = None


class PredictionResultLineIn(BaseModel):
    #: Listen-Slug ('gruene') oder OB-Kandidatur ('ob:rohr').
    slug: str
    seats: int | None = None
    pct: float | None = None


class PredictionPhaseIn(BaseModel):
    phase: Literal["open", "locked", "final"]
    late_scored: bool | None = None


class PredictionSettingsIn(BaseModel):
    """``PUT /api/tipp/admin/einstellungen`` — Schalter je Runde. Nur was
    gesetzt ist, wird geändert."""
    shared_device: bool | None = None
    late_scored: bool | None = None
    #: „Für alle freischalten": Eine Runde, die von selbst zu einer Wahl
    #: entstanden ist, beginnt bei „nur für Angemeldete". Umgekehrt geht es
    #: auch — aber dann verlieren Leute ohne Konto ihren Zugang, nicht ihren
    #: Tipp (der hängt am Cookie und wartet).
    public: bool | None = None


class PredictionPlayerIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=30)
    hidden: bool | None = None
    #: Parteizugehörigkeit korrigieren: ein Listen-Slug, oder ``""`` für
    #: „keine Angabe". Fehlt das Feld, bleibt sie, wie sie ist.
    party: str | None = None
