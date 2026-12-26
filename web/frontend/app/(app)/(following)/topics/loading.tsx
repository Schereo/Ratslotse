// Sofort-Feedback beim Seitenwechsel (Design 29a, P3): Next zeigt diese Datei,
// solange das Bündel der Route lädt. Ohne sie blieb beim ersten Aufruf einer
// Seite der alte Inhalt stehen — es sah aus, als sei der Tipp verpufft.
import { TabLoading } from "@/components/following/tab-loading";

export default function Loading() {
  return <TabLoading rows={3} old={{ title: "w-48", note: "w-72" }} />;
}
