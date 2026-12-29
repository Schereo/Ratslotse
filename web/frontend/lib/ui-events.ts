"use client";

/**
 * Handlungen in der Oberfläche zählen, die sonst keinen Endpunkt aufrufen.
 *
 * Die Befehlspalette zu öffnen ist so eine: Es passiert nur im Browser, und
 * ohne Zähler bliebe „benutzt die überhaupt jemand?" eine Vermutung (Tims
 * Frage vom 22.11.2026). Gezählt wird je Konto und Tag, wie jede andere
 * Funktion — ohne Seite, ohne Eingabe, ohne Uhrzeit.
 *
 * **Die Namen sind eine Positivliste auf dem Server** (`UI_EVENTS` in
 * `web/backend/app/routers/feedback.py`); ein Name, den er nicht kennt, wird
 * abgewiesen. `tests/test_ereignisse.py` hält beide Listen gegeneinander.
 *
 * **Darf nie stören:** `sendAndForget` wirft nicht und wartet auf nichts.
 */
import { apiUrl } from "./api";
import { sendAndForget } from "./send-and-forget";

export type UiEvent = "palette_desktop" | "palette_mobile"
  | "setup_mail_shown" | "setup_mail_yes" | "setup_mail_no"
  | "mail_ask_shown" | "mail_ask_yes" | "mail_ask_no"
  | "passkey_ask_shown" | "passkey_ask_yes" | "passkey_ask_no"
  | "search_question_shown" | "search_question_taken" | "search_hit_opened"
  | "agenda_changes_shown" | "agenda_change_jump" | "agenda_change_attachment"
  // Reported by the iOS app only.
  | "app_session_shown" | "app_session_item"
  | "app_follow_shown" | "app_transcript_saved"
  | "item_path_shown" | "item_path_opened"
  | "agenda_list_shown" | "agenda_list_opened" | "agenda_searched"
  | "bescheid_shown" | "bescheid_on"
  | "decision_page_shown" | "decision_page_more" | "decision_page_source"
  | "topic_upcoming_shown" | "topic_upcoming_opened"
  | "topic_question_shown" | "topic_question_taken"
  | "today_shown" | "today_opened" | "today_hits_shown" | "today_hits_opened"
  | "today_question_asked" | "today_topic_opened"
  | "answer_more_shown"
  | "answer_more_timeline" | "answer_more_parties" | "answer_more_chart"
  | "answer_more_money" | "answer_more_outlook" | "answer_more_map"
  | "answer_more_speeches" | "answer_more_attachments" | "answer_more_press"
  | "faction_opened" | "programme_dispute_opened"
  | "trend_topic_opened" | "trend_word_counted" | "trend_decision_opened"
  | "trend_example_opened"
  | "roster_regrouped" | "roster_topic_chosen" | "roster_person_opened"
  | "plan_row_opened" | "plan_mark_opened" | "plan_question_taken";

/** Counted per account: a guest's event would only come back as a 401. Until
 *  `/auth/me` has answered, events wait here. */
let signedIn: boolean | null = null;
let waiting: UiEvent[] = [];

/** `lib/auth.tsx` says whose page this is. */
export function setEventAccount(account: boolean): void {
  signedIn = account;
  const held = waiting;
  waiting = [];
  if (account) held.forEach(send);
}

export function reportUiEvent(kind: UiEvent): void {
  if (signedIn) send(kind);
  else if (signedIn === null) waiting.push(kind);
}

function send(kind: UiEvent): void {
  sendAndForget(apiUrl("/activity/event"), {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind }),
    keepalive: true,
  });
}
