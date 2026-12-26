import { Suspense } from "react";
import type { Metadata } from "next";
import { FlagSwitch } from "@/components/following/flag-switch";
import { TopicsTab } from "@/components/following/topics-tab";
import { followingMetadata } from "@/lib/following-metadata";
import { TopicsView } from "./view";

export function generateMetadata(): Promise<Metadata> {
  return followingMetadata("topics", {
    title: "Meine Themen",
    description:
      "Deine Suchaufträge an den Oldenburger Stadtrat — jede neue Sitzung wird "
      + "darauf geprüft, Treffer kommen per Mail oder Push.",
  });
}

export default function TopicsPage() {
  // useSearchParams (Vorbefüllung ?neu=, Weiterleitung ?zeig=abos) braucht
  // eine Suspense-Grenze.
  return (
    <Suspense>
      <FlagSwitch tab={<TopicsTab />} old={<TopicsView />} />
    </Suspense>
  );
}
