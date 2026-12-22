import type { Metadata } from "next";
import { FactCheckPage } from "@/components/fact-check/page";

export const metadata: Metadata = { title: "Faktencheck", robots: { index: false } };

export default function Page() {
  return <FactCheckPage />;
}
