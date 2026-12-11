"""Rollen und Rechte eines Kontos — die eine Quelle für beide Frontends.

Ein Konto trägt **mehrere** Rollen (Tabelle ``web_user_roles``); jede Rolle
bündelt eine Menge von **Rechten**. Geprüft wird immer gegen ein Recht, nie
gegen einen Rollennamen:

    if "mandate" in permissions_for(user["roles"]): ...

Der Unterschied ist der ganze Zweck dieser Datei. Ein ``role == "admin"``
verstreut über Router und zwei Frontends heißt, dass jede neue Rolle an
dreißig Stellen nachgezogen werden muss — und die Stelle, die man vergisst,
meldet sich nicht, sie lässt einfach jemanden rein oder sperrt ihn aus. Ein
Recht dagegen wird einmal hier vergeben; wer es hat, ergibt sich.

Deshalb schickt ``/auth/me`` auch die **Rechte** mit und nicht nur die Rollen:
Die Clients sollen `hatRecht(user, "council_tools")` fragen können, ohne zu wissen,
welche Rollen es überhaupt gibt. Eine neue Rolle ist damit ein Eintrag in
``ROLES`` — ohne Frontend-Release, ohne App-Update im Store.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Alle Rechte, die es gibt. Die Liste ist bewusst kurz und grob: Ein Recht
#: beschreibt einen ganzen Bereich, keinen einzelnen Endpunkt. Feiner
#: geschnitten wird erst, wenn sich zwei Rollen innerhalb eines Bereichs
#: wirklich unterscheiden — vorher ist es Verwaltung ohne Nutzen.
#:
#: Der Haushalt hat KEIN Recht mehr (seit 12/2026, Tims Entscheidung
#: 04.12.2026): Er ist öffentlich wie Beschlüsse und Sitzungen, auch ohne
#: Konto. Bis dahin hing er am Recht ``budget`` — erst nur Ratsmitglieder
#: und Fachpublikum, ab 08.11.2026 über die Standardrolle jedes Konto. Die
#: Rolle *Fachpublikum*, die nur dieses Recht trug, ist mit ihm entfallen;
#: steht sie noch in ``web_user_roles``, überliest ``known_roles`` sie.
#:
#: - ``mandate``: ein Ratsmandat — Benachrichtigungen ab Werk vollständig
#:   (jede Tagesordnung jedes abonnierten Gremiums sofort; Tims Entscheidung
#:   06.09.2026: „Leute mit Ratsmitgliedsstatus kriegen per Default alle Abos")
#: - ``admin``:   das Admin-Panel samt allem darunter
#: - ``premium_models``: das größere Modell für die ausführliche Recherche
#:   (``COUNCIL_DEEP_PLUS_MODEL``, Vorgabe GPT-6 Sol). Tims Wunsch
#:   23.09.2026: „eine weitere Rolle, die größere Modelle für die
#:   ausgewählten Nutzer erlaubt“. Gemessen: Sol 0 statt 2 Modellfehler je
#:   Lauf über 55 Recherchen, 23 statt 30 s, aber 5,6 statt 0,42 ct je
#:   Bericht (docs/plan-modellwechsel.md, „Ausführliche Recherche“). Das
#:   Tageskontingent bleibt dasselbe — das Recht ändert das Modell, nicht
#:   die Menge.
#:
#: - ``mcp``: ein persönlicher Schlüssel für den MCP-Server (``/api/mcp``),
#:   über den ein eigener Agent die Ratsdaten abfragt. Tims Wunsch
#:   16.10.2026: „eine extra Rolle […], nur wenn sie die haben, können sie
#:   so ein Token bekommen.“ Ein Recht und kein bloßer Schalter, weil ein
#:   Schlüssel aus der Hand gegeben wird: Wer ihn ausstellt, soll das
#:   ausdrücklich dürfen. Lesend, ohne Haushalt und ohne Sprachmodell auf
#:   unserer Seite.
#:
#: - ``council_tools``: die „Werkzeuge“ für die Ratsarbeit (``/werkzeuge``),
#:   als erstes der Mehrheitsrechner über Rat und Ausschüsse. Tims Wunsch
#:   22.11.2026: „eine Kategorie, die nur Menschen sehen, die Ratsmitglieder
#:   sind“. Ein eigenes Recht und nicht ``mandate``: Das regelt
#:   Benachrichtigungen, und wer die Werkzeuge bekommt (etwa
#:   Fraktionsmitarbeit), soll sich davon unabhängig vergeben lassen.
PERMISSIONS: tuple[str, ...] = ("mandate", "premium_models", "mcp", "council_tools", "admin")


@dataclass(frozen=True)
class Role:
    key: str
    #: Anzeigename — steht so im Admin-Panel und in der App.
    label: str
    #: Ein Satz, der erklärt, was die Rolle darf. Menschentext, kein Bezeichner.
    description: str
    permissions: frozenset[str] = field(default_factory=frozenset)
    #: Rollen, die jedes Konto ohnehin hat, tauchen in der Verwaltung nicht als
    #: vergebbare Kästchen auf.
    assignable: bool = True


#: Die Rolle, die jedes Konto hat — auch ohne Zeile in ``web_user_roles``.
#: Ihre Rechte gelten für alle (``permissions_for``). Vom 08.11. bis 12/2026
#: trug sie ``budget``; seit der Haushalt öffentlich ist, wieder keines.
DEFAULT_ROLE = "user"

ROLES: dict[str, Role] = {
    "user": Role(
        key="user",
        label="Nutzer*in",
        description="Der Standard: Ratsinhalte, eigene Themen, Benachrichtigungen, KI-Frage "
                    "und der Haushalts-Bereich.",
        assignable=False,
    ),
    "research_plus": Role(
        key="research_plus",
        label="Recherche Plus",
        description="Die ausführliche Recherche schreibt ihren Bericht mit einem größeren, "
                    "gründlicheren Modell. Wird zusätzlich zu einer anderen Rolle vergeben; "
                    "das Tageskontingent bleibt gleich.",
        # Bewusst NUR dieses eine Recht: Die Rolle ist ein Zusatz, keine
        # Stufe. Ein Ratsmitglied mit „Recherche Plus“ trägt beide Rollen —
        # ohne eine vierte, die beides bündelt.
        permissions=frozenset({"premium_models"}),
    ),
    "mcp_access": Role(
        key="mcp_access",
        label="MCP-Zugang",
        description="Darf persönliche Schlüssel für den MCP-Server ausstellen und damit "
                    "einen eigenen Agenten (Claude, ChatGPT, Cursor …) an die Ratsdaten "
                    "anschließen — lesend. Wird zusätzlich zu einer anderen "
                    "Rolle vergeben.",
        # Ein Zusatz wie „Recherche Plus“: genau dieses eine Recht.
        permissions=frozenset({"mcp"}),
    ),
    "council_staff": Role(
        key="council_staff",
        label="Fraktionsmitarbeit",
        description="Dieselben Werkzeuge und Benachrichtigungen wie ein Ratsmitglied, "
                    "etwa für Mitarbeitende einer Fraktion — ohne als Ratsmitglied zu gelten.",
        # Tims Wunsch 11.12.2026: „das Gleiche wie die Ratsmitgliederrolle,
        # aber nicht Ratsmitglied heißen". Darum dieselben Rechte unter
        # eigenem Namen — die Rechteprüfung sieht keinen Unterschied, nur
        # Panel, App und die Alt-Spalte `web_users.role` zeigen ihn.
        permissions=frozenset({"mandate", "council_tools"}),
    ),
    "council_member": Role(
        key="council_member",
        label="Ratsmitglied",
        description="Zusätzlich die Werkzeuge für die Ratsarbeit (etwa der Mehrheitsrechner); "
                    "Benachrichtigungen ab Werk vollständig.",
        permissions=frozenset({"mandate", "council_tools"}),
    ),
    "admin": Role(
        key="admin",
        label="Admin",
        description="Das Admin-Panel und jedes andere Recht — Admins sehen alles.",
        # Admin erbt ALLE Rechte, auch später hinzukommende. Eine Aufzählung
        # hier wäre eine zweite Liste, die beim nächsten Recht vergessen wird
        # und dann still einen Admin aussperrt.
        permissions=frozenset(PERMISSIONS),
    ),
}

#: Die Reihenfolge, in der Rollen angezeigt und in die Kompatibilitäts-Spalte
#: `web_users.role` geschrieben werden — schwächste zuerst.
#:
#: „Schwächste zuerst" heißt hier: nach Umfang der Rechte.
#:
#: *Recherche Plus* steht direkt nach dem Standard: Sie ist ein Zusatz, der
#: neben jeder anderen Rolle vergeben wird, und soll in der Alt-Spalte nie
#: eine davon verdrängen — ein Ratsmitglied mit Recherche Plus erscheint dort
#: als Ratsmitglied, ein Admin als Admin. Dasselbe gilt für *MCP-Zugang*.
#:
#: *Fraktionsmitarbeit* steht vor *Ratsmitglied*: Gleiche Rechte, aber wer
#: beides trägt (etwa nach einem Nachrücken ins Mandat), erscheint als
#: Ratsmitglied.
ROLE_ORDER: tuple[str, ...] = ("user", "research_plus", "mcp_access", "council_staff",
                               "council_member", "admin")


def known_roles(roles) -> list[str]:
    """Aus einer beliebigen Menge die bekannten Rollen, in fester Reihenfolge.

    Unbekannte Werte fliegen raus statt zu werfen: In einer gewachsenen
    Datenbank kann eine abgeschaffte Rolle stehen, und ein 500er beim Anmelden
    wäre der schlechteste denkbare Umgang damit.
    """
    vorhanden = {str(r) for r in (roles or [])}
    return [k for k in ROLE_ORDER if k in vorhanden]


def permissions_for(roles) -> frozenset[str]:
    """Die Vereinigung der Rechte aller (bekannten) Rollen — immer samt der
    Standardrolle, die jedes Konto trägt."""
    aus: set[str] = set(ROLES[DEFAULT_ROLE].permissions)
    for key in known_roles(roles):
        aus |= ROLES[key].permissions
    return frozenset(aus)


def primary_role(roles) -> str:
    """Die stärkste Rolle — für die Alt-Spalte `web_users.role` und für die
    ausgelieferte iOS-App, die `role` als Pflichtfeld liest und `isAdmin`
    daraus ableitet. Ohne bekannte Rolle: der Standard."""
    bekannt = known_roles(roles)
    return bekannt[-1] if bekannt else DEFAULT_ROLE


def catalog() -> list[dict]:
    """Der Rollen-Katalog für das Admin-Panel. Beide Frontends bauen ihre
    Auswahl daraus, statt Rollennamen abzutippen — eine neue Rolle erscheint
    dort dann ohne Frontend-Änderung."""
    return [
        {
            "key": r.key,
            "label": r.label,
            "description": r.description,
            "permissions": sorted(r.permissions),
            "assignable": r.assignable,
        }
        for r in (ROLES[k] for k in ROLE_ORDER)
    ]
