# Configuration via `.env`

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

Local development and the servers use separate `.env` files. They are not
checked in. The values below are a selection; more options are in the
respective configuration modules and in the
[operations documentation](https://ratslotse.de/docs/betrieb/).

```
OPENROUTER_API_KEY=...
WEB_JWT_SECRET=...                   # signing secret for session tokens
WEB_ADMIN_EMAIL=...                  # becomes admin once this address is registered *and confirmed*
CORS_ORIGINS=https://ratslotse.de
RESEND_API_KEY=...                   # mail sending (Resend), sending-only key
EMAIL_FROM=Ratslotse <noreply@ratslotse.de>
EMAIL_REPLY_TO=...                   # reply-to of every mail (otherwise replies would go to noreply@)
APP_BASE_URL=https://ratslotse.de
FEEDBACK_EMAIL=...                   # recipient of user feedback
ALERT_EMAIL=...                      # cron failure alerts (fallback: WEB_ADMIN_EMAIL)
FASTEMBED_CACHE_PATH=~/.cache/fastembed  # persistent model cache (otherwise /tmp → gone after a reboot)
SIGNUP_REQUIRES_APPROVAL=0            # "1" = new accounts wait for approval in the admin panel (dev)
FEATURE_FLAGS=                        # feature flags, comma-separated (see kern/features.py); `*` = all (dev)
APP_RELEASE_STATUS=internal           # iOS app release state for admin stats & logs: `internal` (TestFlight) or `public` (App Store)
RATSLOTSE_PERSON_LOCKS=~/secrets/person-locks.json  # list of locked people, outside the app folder, 0600 (docs/rules/objections.md); empty = no lock
INDEXNOW_KEY=                         # prod only: key for IndexNow (council/indexnow.py), e.g. `openssl rand -hex 16`; empty = nothing is reported
APPLE_BUNDLE_ID=de.ratslotse.app     # Sign in with Apple: aud of the native app (default fits)
APPLE_SERVICE_ID=de.ratslotse.web    # Sign in with Apple in the browser (Services ID; empty = web flow off)
APPLE_TEAM_ID=…                       # required to revoke Apple tokens when an account is deleted
APPLE_KEY_ID=…                        # key ID of the Sign in with Apple key
APPLE_PRIVATE_KEY='-----BEGIN PRIVATE KEY-----\\n…'  # .p8 content, never check in
BACKUP_RESTIC_REPO=sftp:storagebox:restic  # optional: encrypted restic off-site repository
BACKUP_RESTIC_PASSWORD_FILE=~/.config/ratslotse/restic-password  # 0600 password file for restic
BACKUP_RSYNC_TARGET=user@host:pfad/  # optional (legacy): unencrypted rsync mirror of DB backups
BACKUP_RSYNC_SSH_PORT=22             # SSH port of the legacy rsync backup target
# Council LLM (optional, defaults apply)
COUNCIL_PROTOCOL_MODEL=deepseek/deepseek-v4-pro
COUNCIL_TOPIC_MODEL=deepseek/deepseek-v4-pro
COUNCIL_GOAL_MODEL=deepseek/deepseek-v4-pro
COUNCIL_EMBED_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
COUNCIL_RECAP_MODEL=deepseek/deepseek-v4-pro
COUNCIL_VIDEO_MODEL=openai/gpt-5.6-luna     # reads voting results from session transcripts
COUNCIL_STT_MODEL=google/gemini-3.1-flash-lite  # fallback transcription of the livestream without Gladia (audio input)
WAHLABEND_ELECTION=ratswahl-2026          # which election /wahlabend shows (kommunalwahl/wahlen/); empty = the latest
WAHLABEND_VOTEMANAGER_URL=...             # base URL of the Votemanager, overrides the election's own
WAHLABEND_COLUMNS=gruene,spd,cdu,…        # escape hatch: column order of the open data CSVs
COUNCIL_STREAM_URL=https://cdn.oeins.de/sd480/index.m3u8  # O1 livestream (HLS)
COUNCIL_RECORD_MAX_HOURS=6                  # cap on the session recording
COUNCIL_CHUNK_SECONDS=30                    # chunk length of the recording without streaming (live tracking)
GLADIA_API_KEY=...                          # streaming transcription (council/stream_stt.py); empty = audio chunks
GLADIA_REGION=eu-west                       # Gladia region (EU)
COUNCIL_STT_BEHALTEN=20                     # chunks per session kept for the transcription eval (council/stt_retain.py); 0 = off
COUNCIL_LIVE_WINDOW_SECONDS=15              # interval of the live tracking when streaming
COUNCIL_LIVE_TRACKER_MODEL=google/gemini-3.5-flash-lite  # model of the live tracking (which agenda item is running)
COUNCIL_CLAIM_GATE_MODEL=typesafe/jev-1.16               # live fact check: fast Decisions-API gate before claim detection
COUNCIL_CLAIM_DETECT_MODEL=google/gemini-3.5-flash-lite  # live fact check: detect claims in transcript windows (default: COUNCIL_LIVE_TRACKER_MODEL)
COUNCIL_CLAIM_CHECK_MODEL=openai/gpt-6-luna              # live fact check: verify claims against item documents
COUNCIL_CLAIM_CHECK_EFFORT=low                           # live fact check: reasoning effort for check (`none`, `low`, `default`, …)
COUNCIL_CLAIM_CONFIRM_MODEL=anthropic/claude-haiku-5.5   # live fact check: second-opinion confirmation on differs verdicts
COUNCIL_CLAIM_CONFIRM_EFFORT=low                         # live fact check: reasoning effort for differs confirmation (`none`, `low`, `default`, …)
COUNCIL_CLAIM_MAX_USD=3                                  # live fact check: cost cap in USD per recorded session (council/live_claims.py)
COUNCIL_ASSISTANT_MODEL=openai/gpt-6-luna        # Lotti's explanations (without ZDR: llm.ZDR_VERZICHT; default fits)
COUNCIL_QA_MODEL=openai/gpt-6-luna               # answer model of the AI question (accurate over fast; default fits)
COUNCIL_QA_EXPAND_MODEL=openai/gpt-5.6-luna  # question analysis of the AI question (Azure EU, with ZDR; default fits)
COUNCIL_DEEP_MODEL=                  # report of the in-depth research; empty = COUNCIL_QA_MODEL
COUNCIL_DEEP_PLUS_MODEL=openai/gpt-6-sol  # the same report for accounts with the premium_models permission (role "Recherche Plus"); empty = like COUNCIL_DEEP_MODEL
COUNCIL_RETRIEVAL_KLASSISCH=0        # "1" = kill switch: retrieval as it was before the template chunk expansion
COUNCIL_TERMS_MODEL=openai/gpt-6-luna        # suggest technical terms from the template (council/vorlage_begriffe.py; default fits)
COUNCIL_TERMS_VERIFY_MODEL=openai/gpt-6-sol  # … and check every explanation — only what passes appears (default fits)
TERMS_MAX_USD=0.25                   # cost limit of the technical terms per cron run (vorlagen_dossiers, only with flag begriffe-aus-vorlage)
COUNCIL_PROGRAM_MODEL=openai/gpt-6-luna         # place election programmes against an agenda item (council/programm_bezug.py; default fits)
COUNCIL_PROGRAM_VERIFY_MODEL=openai/gpt-6-sol   # … and confirm every placement — otherwise it does not appear (default fits)
PROGRAM_MAX_USD=0.25                 # cost limit of the programme placements per cron run (only with flag wahlprogramm-am-punkt)
# City comparison (check_cities.py) — the most expensive and longest cron
CITIES_MAX_SECONDS=14400             # time limit per run; 0 lifts it (manual backfill)
CITIES_MAX_USD=2                     # cost limit per run across ALL stages; 0 lifts it
CITIES_ANNOTATE_MAX=3000             # items per run (cap against the backlog)
CITIES_FIT_WORKERS=8                 # concurrent judgements; more = faster, not more expensive
# Weekly run (weekly_enrich.py)
WEEKLY_STEP_MAX_SECONDS=10800        # maximum duration per step; 0 lifts it
WEEKLY_ENRICH_MAX_SECONDS=           # time limit for the whole run (empty = none); a waiting deploy ends it anyway
# Cost alarm in the heartbeat (check_herzschlag.py)
LLM_TAGESKOSTEN_ALARM_USD=5          # mail when the previous day's model costs exceed this; 0 = off
RATSLOTSE_RIS_PROBE=                 # "0" switches off the daily council info probe in the heartbeat (see council/ris.py::probe)
# OpenRouter provider routing (GDPR) — excludes Chinese providers, requires ZDR
NWZ_OPENROUTER_ROUTING=on            # "off" = kill switch
NWZ_OPENROUTER_IGNORE=deepseek,baidu,streamlake,siliconflow,alibaba
NWZ_OPENROUTER_ZDR=1                 # "0" relaxes the zero data retention requirement (only applies to user paths anyway, see kern/llm.py::OHNE_NUTZEREINGABE)
RATSLOTSE_KI_AUSSERHALB_EU=           # escape hatch: "1" lets user input run outside the EU again during an outage (see kern/llm.py::EU_ZUERST); otherwise EU ONLY
# Detour via Tim's NAS for targets that block Hetzner addresses (kern/proxy.py)
RATSLOTSE_PROXY_URL=socks5h://nutzer:passwort@100.118.52.13:1080   # SOCKS on the NAS, only via the tailnet
RATSLOTSE_PROXY_HOSTS=gisportal4ol.oldenburg.de,youtube.com         # only these hosts (+ subdomains) take the detour
```
