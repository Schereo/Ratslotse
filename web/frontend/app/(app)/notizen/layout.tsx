import type { Metadata } from "next";

/** Nur, um der Seite einen Namen zu geben (s. `app/(app)/bookmarks/layout.tsx`). */
export const metadata: Metadata = {
  title: "Meine Notizen",
  description: "Alle eigenen und gemeinsamen Notizen zu Punkten und Beschlüssen.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
