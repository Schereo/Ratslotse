import type { NotifyTargets } from "./state";

type DossierLink = { title: string; page_slug: string; topic_name?: string };

/** The topic a page about one matter can offer: the curated topic page it
 *  belongs to, else the place or project its title is about. That name comes
 *  from the backend (`title_topic`, `council/follow_topic.py`) — it knows which
 *  names are only the sender or a word of the administration. */
export function topicTarget({ dossier, name, decisionId }: {
  dossier?: DossierLink | null;
  name?: string | null;
  /** The decision the name stands on (guests can only follow names of a page). */
  decisionId?: number;
}): NotifyTargets["topic"] {
  if (dossier) {
    return {
      name: dossier.topic_name ?? dossier.title, aliases: [dossier.title],
      mail: { topic_slug: dossier.page_slug },
    };
  }
  return name ? { name, mail: decisionId != null ? { decision_id: decisionId } : undefined } : null;
}
