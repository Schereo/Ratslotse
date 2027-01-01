"use client";

import { notFound } from "next/navigation";
import { DetailSkeleton } from "@/components/ui";
import { PreparationPage } from "@/components/werkzeuge/preparation";
import { featureAktiv, useAppConfig, useConfigPending } from "@/lib/features";

export function PreparationGate() {
  const config = useAppConfig();
  const configPending = useConfigPending();
  if (configPending) return <DetailSkeleton />;
  if (!featureAktiv(config.data, "eigene-sitzungen")) notFound();
  return <PreparationPage />;
}
