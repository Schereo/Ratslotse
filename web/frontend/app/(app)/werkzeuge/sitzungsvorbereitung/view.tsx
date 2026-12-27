"use client";

import { notFound } from "next/navigation";
import { DetailSkeleton } from "@/components/ui";
import { PreparationPage } from "@/components/werkzeuge/preparation";
import { featureAktiv, useAppConfig } from "@/lib/features";

export function PreparationGate() {
  const config = useAppConfig();
  if (config.isPending) return <DetailSkeleton />;
  if (!featureAktiv(config.data, "eigene-sitzungen")) notFound();
  return <PreparationPage />;
}
