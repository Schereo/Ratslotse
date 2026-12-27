"use client";

// Sofort-Feedback beim Seitenwechsel (Design 29a, P3): dasselbe Bild, das die
// Seite zeigt, bis klar ist, ob der Schalter an ist. Die Datei gilt auch für
// die Seite einer einzelnen Idee darunter — die hat eine andere Form.
import { usePathname } from "next/navigation";
import { IdeasSkeleton } from "@/components/ideen/skeleton";
import { DetailSkeleton } from "@/components/ui";
import { pfad } from "@/lib/utils";

export default function Loading() {
  return pfad(usePathname()) === "/council/ideen" ? <IdeasSkeleton /> : <DetailSkeleton />;
}
