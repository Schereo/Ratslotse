# Konfiguration über `.env`

> Die Kurzfassung steht in der [`AGENTS.md`](../../AGENTS.md) im Repo-Root.
> Hier stehen die Einzelheiten und die Begründungen — das „Warum“, das
> man braucht, wenn eine Regel im Weg zu stehen scheint.

Lokale Entwicklung und Server verwenden getrennte `.env`-Dateien. Sie werden
nicht eingecheckt. Die folgenden Werte sind eine Auswahl; weitere Optionen
stehen in den jeweiligen Konfigurationsmodulen und der
[Betriebsdokumentation](https://ratslotse.de/docs/betrieb/).

```
OPENROUTER_API_KEY=...
WEB_JWT_SECRET=...                   # Signiergeheimnis für Session-Tokens
WEB_ADMIN_EMAIL=...                  # wird Admin, sobald diese Adresse registriert *und bestätigt* ist
CORS_ORIGINS=https://ratslotse.de
RESEND_API_KEY=...                   # E-Mail-Versand (Resend), sending-only Key
EMAIL_FROM=Ratslotse <noreply@ratslotse.de>
EMAIL_REPLY_TO=...                   # Antwortadresse aller Mails (sonst ginge eine Antwort an noreply@)
APP_BASE_URL=https://ratslotse.de
FEEDBACK_EMAIL=...                   # Empfänger des Nutzer-Feedbacks
ALERT_EMAIL=...                      # Cron-Fehler-Alarme (Fallback: WEB_ADMIN_EMAIL)
FASTEMBED_CACHE_PATH=~/.cache/fastembed  # persistenter Modell-Cache (sonst /tmp → weg beim Reboot)
SIGNUP_REQUIRES_APPROVAL=0            # "1" = neue Konten warten auf Freischaltung im Admin-Panel (dev)
FEATURE_FLAGS=                        # Feature-Schalter, kommagetrennt (s. kern/features.py); `*` = alle (dev)
APPLE_BUNDLE_ID=de.ratslotse.app     # Sign in with Apple: aud der nativen App (Default passt)
APPLE_SERVICE_ID=de.ratslotse.web    # Sign in with Apple im Browser (Services ID; leer = Web-Flow aus)
APPLE_TEAM_ID=…                       # Pflicht für Apple-Token-Widerruf bei Kontolöschung
APPLE_KEY_ID=…                        # Key-ID des Sign-in-with-Apple-Schlüssels
APPLE_PRIVATE_KEY='-----BEGIN PRIVATE KEY-----\\n…'  # .p8-Inhalt, nie einchecken
BACKUP_RSYNC_TARGET=user@host:pfad/  # optional: Off-Site-Mirror der DB-Backups
BACKUP_RSYNC_SSH_PORT=22             # SSH-Port des Backup-Ziels
# Stadtrat-LLM (optional, Defaults greifen)
COUNCIL_PROTOCOL_MODEL=deepseek/deepseek-v4-pro
COUNCIL_TOPIC_MODEL=deepseek/deepseek-v4-pro
COUNCIL_GOAL_MODEL=deepseek/deepseek-v4-pro
COUNCIL_EMBED_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
COUNCIL_RECAP_MODEL=deepseek/deepseek-v4-pro
COUNCIL_VIDEO_MODEL=openai/gpt-5.6-luna     # liest Abstimmungsergebnisse aus Sitzungs-Transkripten
COUNCIL_STT_MODEL=google/gemini-3.1-flash-lite  # Rückfall-Transkription des Livestreams ohne Gladia (Audio-Input)
WAHLABEND_ELECTION=ratswahl-2026          # welche Wahl /wahlabend zeigt (kommunalwahl/wahlen/); leer = die jüngste
WAHLABEND_VOTEMANAGER_URL=...             # Basis-URL des Votemanagers, überschreibt die der Wahl
WAHLABEND_COLUMNS=gruene,spd,cdu,…        # Notausgang: Spaltenreihenfolge der Open-Data-CSVs
COUNCIL_STREAM_URL=https://cdn.oeins.de/sd480/index.m3u8  # O1-Livestream (HLS)
COUNCIL_RECORD_MAX_HOURS=6                  # Kappe des Sitzungs-Mitschnitts
COUNCIL_CHUNK_SECONDS=30                    # Stücklänge des Mitschnitts ohne Streaming (Live-Verfolgung)
GLADIA_API_KEY=...                          # Streaming-Transkription (council/stream_stt.py); leer = Audio-Stücke
GLADIA_REGION=eu-west                       # Gladia-Region (EU)
COUNCIL_STT_BEHALTEN=20                     # Stücke je Sitzung für die Transkriptions-Eval aufheben (council/stt_retain.py); 0 = aus
COUNCIL_LIVE_WINDOW_SECONDS=15              # Takt der Live-Verfolgung beim Streaming
COUNCIL_LIVE_TRACKER_MODEL=google/gemini-3.5-flash-lite  # Modell der Live-Verfolgung (welcher TOP läuft)
COUNCIL_ASSISTANT_MODEL=openai/gpt-6-luna        # Lottis Erklärungen (ohne ZDR: llm.ZDR_VERZICHT; Default passt)
COUNCIL_QA_MODEL=openai/gpt-6-luna               # Antwort-Modell der KI-Frage (genau vor schnell; Default passt)
COUNCIL_QA_EXPAND_MODEL=openai/gpt-5.6-luna  # Frage-Analyse der KI-Frage (Azure EU, mit ZDR; Default passt)
COUNCIL_DEEP_MODEL=                  # Bericht der ausführlichen Recherche; leer = COUNCIL_QA_MODEL
COUNCIL_DEEP_PLUS_MODEL=openai/gpt-6-sol  # derselbe Bericht für Konten mit Recht premium_models (Rolle „Recherche Plus“); leer = wie COUNCIL_DEEP_MODEL
COUNCIL_RETRIEVAL_KLASSISCH=0        # "1" = Notausschalter: Retrieval-Stand vor dem Vorlagen-Chunk-Ausbau
COUNCIL_TERMS_MODEL=openai/gpt-6-luna        # Fachwörter aus der Vorlage vorschlagen (council/vorlage_begriffe.py; Default passt)
COUNCIL_TERMS_VERIFY_MODEL=openai/gpt-6-sol  # … und jede Erklärung prüfen — nur was besteht, erscheint (Default passt)
TERMS_MAX_USD=0.25                   # Kostengrenze der Fachwörter je Cron-Lauf (vorlagen_dossiers, nur mit Schalter begriffe-aus-vorlage)
COUNCIL_PROGRAM_MODEL=openai/gpt-6-luna         # Wahlprogramme zum Punkt einordnen (council/programm_bezug.py; Default passt)
COUNCIL_PROGRAM_VERIFY_MODEL=openai/gpt-6-sol   # … und jede Einordnung bestätigen — sonst erscheint sie nicht (Default passt)
PROGRAM_MAX_USD=0.25                 # Kostengrenze der Wahlprogramm-Einordnungen je Cron-Lauf (nur mit Schalter wahlprogramm-am-punkt)
# Städtevergleich (check_cities.py) — der teuerste und längste Cron
CITIES_MAX_SECONDS=14400             # Frist je Lauf; 0 hebt sie auf (Nachlauf von Hand)
CITIES_MAX_USD=2                     # Kostengrenze je Lauf über ALLE Stufen; 0 hebt sie auf
CITIES_ANNOTATE_MAX=3000             # Stückzahl je Lauf (Deckel gegen den Rückstau)
CITIES_FIT_WORKERS=8                 # gleichzeitige Urteile; mehr = schneller, nicht teurer
# Wochenlauf (weekly_enrich.py)
WEEKLY_STEP_MAX_SECONDS=10800        # Höchstdauer je Schritt; 0 hebt sie auf
WEEKLY_ENRICH_MAX_SECONDS=           # Frist für den ganzen Lauf (leer = keine); ein wartender Deploy beendet ihn ohnehin
# Kostenalarm im Herzschlag (check_herzschlag.py)
LLM_TAGESKOSTEN_ALARM_USD=5          # Mail, wenn die Modellkosten des Vortags darüber liegen; 0 = aus
RATSLOTSE_RIS_PROBE=                 # "0" schaltet die tägliche Ratsinfo-Probe im Herzschlag ab (s. council/ris.py::probe)
# OpenRouter Provider-Routing (DSGVO) — schließt China-Anbieter aus, verlangt ZDR
NWZ_OPENROUTER_ROUTING=on            # "off" = Notausschalter
NWZ_OPENROUTER_IGNORE=deepseek,baidu,streamlake,siliconflow,alibaba
NWZ_OPENROUTER_ZDR=1                 # "0" lockert die Zero-Data-Retention-Pflicht (gilt ohnehin nur für Nutzer-Pfade, s. kern/llm.py::OHNE_NUTZEREINGABE)
RATSLOTSE_KI_AUSSERHALB_EU=           # Notausgang: "1" lässt Nutzereingaben bei Ausfall wieder außerhalb der EU laufen (s. kern/llm.py::EU_ZUERST); sonst NUR EU
# Umweg über Tims NAS für Ziele, die Hetzner-Adressen sperren (kern/proxy.py)
RATSLOTSE_PROXY_URL=socks5h://nutzer:passwort@100.118.52.13:1080   # SOCKS auf dem NAS, nur übers Tailnet
RATSLOTSE_PROXY_HOSTS=gisportal4ol.oldenburg.de,youtube.com         # nur diese Hosts (+ Subdomains) gehen den Umweg
```
