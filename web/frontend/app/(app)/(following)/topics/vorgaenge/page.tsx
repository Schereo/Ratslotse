import type { Metadata } from "next";
import { FlagSwitch } from "@/components/following/flag-switch";
import { MattersTab, ToTopics } from "@/components/following/matters-tab";
import { followingMetadata } from "@/lib/following-metadata";

export function generateMetadata(): Promise<Metadata> {
  return followingMetadata("matters", {
    title: "Verfolgte Vorgänge",
    description: "Vorlagen, die du durch die Gremien begleitest — mit der letzten und der nächsten Station.",
  });
}

export default function MattersPage() {
  // Before the flag the followed matters stand at the end of "Meine Themen".
  return <FlagSwitch tab={<MattersTab />} old={<ToTopics />} />;
}
