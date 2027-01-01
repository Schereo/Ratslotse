import type { Metadata } from "next";
import { CommitteesTab } from "@/components/following/committees-tab";
import { FlagSwitch } from "@/components/following/flag-switch";
import { followingMetadata } from "@/lib/following-metadata";
import { AbosView } from "./view";

export function generateMetadata(): Promise<Metadata> {
  return followingMetadata("committees", {
    title: "Ausschuss-Abos",
    description:
      "Gremien des Oldenburger Stadtrats abonnieren — Benachrichtigung, sobald "
      + "eine Tagesordnung veröffentlicht wird oder sich ändert.",
  });
}

export default function AbosPage() {
  return <FlagSwitch tab={<CommitteesTab />} old={<AbosView />} />;
}
