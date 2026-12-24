"use client";

import { notFound, useSearchParams } from "next/navigation";
import { DetailSkeleton, PageHeader } from "@/components/ui";
import { FolderChoice, SessionFolder } from "@/components/werkzeuge/session-folder";
import { featureAktiv, useAppConfig } from "@/lib/features";

export function FolderPage() {
  const ksinr = Number(useSearchParams().get("ksinr"));
  const config = useAppConfig();
  if (config.isPending) return <DetailSkeleton />;
  if (!featureAktiv(config.data, "sitzungsmappe")) notFound();
  if (Number.isInteger(ksinr) && ksinr > 0) return <SessionFolder ksinr={ksinr} />;
  return (
    <div className="space-y-6">
      <PageHeader title="Sitzungsmappe" description="Eine Sitzung als ein Dokument zum Vorbereiten, am Bildschirm oder ausgedruckt." />
      <FolderChoice />
    </div>
  );
}
