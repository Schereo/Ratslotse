"""Backend configuration, read from environment (shares the bot's .env)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# repo root = web/backend/app/config.py -> parents[3]
ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    # Auth
    web_jwt_secret: str = "dev-insecure-change-me"
    # Laufzeit des Sitzungs-Cookies. Lang, weil die Sitzung sich bei Nutzung
    # still verlängert (app/session.py) — wer die Seite regelmäßig benutzt,
    # bleibt angemeldet; wer sie ein Vierteljahr nicht anfasst, meldet sich neu
    # an. Widerruf läuft unabhängig davon über token_version.
    access_token_expire_minutes: int = 60 * 24 * 90  # 90 Tage
    # Ab wann verlängert wird: sobald weniger als so viel Restlaufzeit übrig
    # ist. Die Hälfte der Laufzeit heißt „höchstens ein Set-Cookie alle 45
    # Tage" — danach ist das Token wieder frisch. 0 schaltet die Verlängerung ab.
    session_renew_within_minutes: int = 60 * 24 * 45  # 45 Tage
    # The native iOS app stores the JWT in the Keychain and can't rely on
    # cookies at all; it refreshes the token on every /auth/me instead.
    # Revocation still works via token_version (bumped on password change/reset).
    app_access_token_expire_minutes: int = 60 * 24 * 90  # 90 days
    # Native builds check this value before authenticated bootstrap requests.
    # Zero keeps every build enabled until an operator deliberately raises it.
    app_min_build: int = 0
    app_update_notice: str = ""
    # This address becomes admin once it registers AND confirms its email — and
    # only while the deployment has no admin yet (see routers/auth.py). Without
    # email delivery: scripts/grant_admin.py.
    web_admin_email: str = ""
    # Secure cookies require HTTPS (or localhost, which browsers treat as
    # secure). Keep True for production; tests/non-localhost HTTP set it False.
    cookie_secure: bool = True

    # Schnittstelle für den Social-Media-Bot (ratslotse-social, eigenes Repo,
    # läuft auf einer anderen Maschine). Ohne Token sind die Endpunkte AUS —
    # eine Standard-Installation exponiert nichts.
    social_api_token: str = ""
    # Instagram webhook: Meta reports new comments to
    # ``/api/social/instagram/webhook``, so the bot can answer at once. Off
    # without both values. The verify token is a string of our own choice,
    # entered here and in the Meta app. The secrets sign every report;
    # comma-separated, because a Meta app and its Instagram app have one each
    # and Meta does not say which one signs.
    instagram_webhook_verify_token: str = ""
    instagram_app_secrets: str = ""
    # Wohin die gerenderten Karten fallen und unter welcher Adresse sie
    # ausgeliefert werden. Instagram holt die Bilder selbst von dort ab,
    # deshalb muss der Pfad öffentlich erreichbar sein.
    social_media_dir: str = str(ROOT / "web" / "frontend" / "public" / "social")
    social_media_base_url: str = "https://ratslotse.de/social"

    # Sign in with Apple (RL-1002): erlaubte aud-Werte des Identity-Tokens.
    # Bundle-ID deckt die native App ab, die Services ID den Browser-Flow.
    # Beide sind feste Kennungen unserer App, keine Geheimnisse — deshalb als
    # Default hier und nicht nur als Umgebungsvariable. Vorher stand die
    # Services ID leer: Der Browser schickte (fest verdrahtet in lib/apple.ts)
    # `de.ratslotse.web`, der Server kannte den Wert aber nur, wenn jemand
    # APPLE_SERVICE_ID gesetzt hatte — fehlte sie, lief jede Web-Anmeldung in
    # ein 401. Überschreibbar bleibt beides.
    apple_bundle_id: str = "de.ratslotse.app"
    apple_service_id: str = "de.ratslotse.web"
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""

    # Nutzungsstatistik: Adressen auf diesen Domänen zählen nicht als echte
    # Nutzung (kommagetrennt, z. B. "timsigl.de,test.de"). Konten mit der
    # Adminrolle fallen ohnehin heraus. Ohne diese Liste misst der
    # Kohorten-Trichter zu einem großen Teil die eigenen Testkonten.
    stats_exclude_domains: str = ""

    # Admin-LLM-Kosten (Design 21a): Monatsbudget für die Budget-Ampel
    # (Warnung ab 80 %). Reine Anzeige-Schwelle, drosselt nichts.
    llm_budget_monthly: float = 40.0

    # Databases (shared with the bot)
    ratslotse_db: str = str(ROOT / "data" / "ratslotse.sqlite")
    council_db: str = str(ROOT / "data" / "council.sqlite")
    # Städte-Speicher: Ratsdokumente anderer Kommunen (council/cities/).
    # Eigene Datei, weil ein Vollneuaufbau der Städte die Rats-Datenbank nicht
    # berühren darf und der lokale Abzug ohne sie auskommen soll. Dieselben
    # Vorgaben liest council.cities.default_paths() für die Skripte.
    cities_db: str = str(ROOT / "data" / "cities.sqlite")
    cities_files_dir: str = str(ROOT / "data" / "cities-files")
    cities_raw_dir: str = str(ROOT / "data" / "cities-raw")

    # Telegram bot username, used to render link instructions in the UI

    # CORS: comma-separated origins for local dev. In production the frontend is
    # served same-origin behind nginx, so this is only needed during development.
    cors_origins: str = "http://localhost:3000"

    # Email (Resend) — used to notify admins about pending registrations.
    # Read from .env directly (the cron jobs use os.environ via load_dotenv;
    # the backend passes these explicitly so it doesn't depend on the process env).
    resend_api_key: str = ""
    email_from: str = "Ratslotse <noreply@ratslotse.de>"
    app_base_url: str = "https://ratslotse.de"
    feedback_email: str = ""  # where user feedback is sent; falls back to web_admin_email
    # SIGNUP_REQUIRES_APPROVAL=1: new accounts start as ``disabled`` and an admin
    # unlocks them in the panel (Web-Nutzer*innen). Meant for dev.ratslotse.de,
    # which is public without Basic-Auth since 10/2026 but sends no mail — so
    # every signup would otherwise be active at once, on the dev LLM key.
    signup_requires_approval: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        out: list[str] = []
        for o in (s.strip() for s in self.cors_origins.split(",")):
            if o and o not in out:
                out.append(o)
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
