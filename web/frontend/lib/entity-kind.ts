import { Boxes, Building2, MapPin, type LucideIcon } from "lucide-react";

/** What kind of topic an entity is. In a file of its own so that the search
 *  can name one without loading the directory of all topics. */
export const ENTITY_KIND: Record<string, { label: string; plural: string; Icon: LucideIcon }> = {
  place: { label: "Ort", plural: "Orte", Icon: MapPin },
  organisation: { label: "Organisation", plural: "Organisationen", Icon: Building2 },
  project: { label: "Projekt", plural: "Projekte", Icon: Boxes },
};
