/* Joining a shared note from an invite, inside the app — WITHOUT a surface of
   its own. The app draws the invite natively (`NoteInviteSheet`: who invites
   to what, the buttons, every state) and loads this page hidden only for the
   step that needs the data key; it reports back with one event.

   The same two ways as the web page (`app/notiz-einladung/page.tsx`): a LINK
   carries the secret in its fragment (`joinByLink`); an invite by ADDRESS is
   accepted (`acceptInvitation`) and joined once a member has handed the note
   over (`joinInvitation`) — until then `accepted`, and the app asks again. */

import type { Offen } from "@/components/notiz/notiz-schloss";
import { api } from "@/lib/api";
import { acceptInvitation, joinByLink, joinInvitation } from "@/lib/shared-note-invite";
import type { ApiAntwort } from "@/lib/vertrag";
import { emit, type EmbedConfig } from "./bridge";

type LinkInfo = ApiAntwort<"/note-invites/{invite_id}">;
type AdressInfo = ApiAntwort<"/note-invites/address/{invite_id}">;

const NEU_SCHICKEN = "Die Einladung passt nicht mehr. Lass dich noch einmal einladen.";

function oeffnen(i: { target_kind: string; target_key: string; note_id: string }) {
  emit({ type: "opened", target_kind: i.target_kind, target_key: i.target_key, note_id: i.note_id });
}

export async function beitreten(o: Offen, invite: NonNullable<EmbedConfig["invite"]>): Promise<void> {
  try {
    if (invite.address) {
      const pfad = `/note-invites/address/${encodeURIComponent(invite.address)}`;
      let info = await api.get<AdressInfo>(pfad);
      if (info.already_member) return oeffnen(info);
      if (!info.accepted) info = await acceptInvitation(info, o.dk, o.keyVersion);
      if (!info.grant) return emit({ type: "accepted" });
      const n = await joinInvitation(info, o.dk, o.keyVersion, o.owner);
      return n ? oeffnen({ ...info, note_id: n.id }) : emit({ type: "failed", message: NEU_SCHICKEN });
    }
    if (!invite.id || !invite.secret) return emit({ type: "failed", message: NEU_SCHICKEN });
    const info = await api.get<LinkInfo>(`/note-invites/${encodeURIComponent(invite.id)}`);
    if (!info.already_member && !await joinByLink(info, invite.secret, o.dk, o.keyVersion)) {
      return emit({ type: "failed", message: "Der Link ist unvollständig. Lass ihn dir noch einmal schicken." });
    }
    oeffnen(info);
  } catch (e) {
    emit({ type: "failed", message: e instanceof Error && e.message ? e.message : "Das hat nicht geklappt." });
  }
}
