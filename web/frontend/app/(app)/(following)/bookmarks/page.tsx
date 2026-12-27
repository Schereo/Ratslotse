import type { Metadata } from "next";
import { FlagSwitch } from "@/components/following/flag-switch";
import { SavedTab } from "@/components/following/saved-tab";
import { followingMetadata } from "@/lib/following-metadata";
import { BookmarksView } from "./view";

// Der Titel ist derselbe wie in `kern/knowledge.py` (Lottis Seitenwissen).
export function generateMetadata(): Promise<Metadata> {
  return followingMetadata("saved", {
    title: "Merkliste",
    description: "Gemerkte Beschlüsse, Sitzungen und Antworten.",
  });
}

export default function BookmarksPage() {
  return <FlagSwitch tab={<SavedTab />} old={<BookmarksView />} />;
}
