import { Suspense } from "react";
import { ElectionsSkeleton } from "@/components/wahlen/frame";
import { WahlenView } from "@/components/wahlen/view";

export default function WahlenSeite() {
  return (
    <Suspense fallback={<ElectionsSkeleton />}>
      <WahlenView />
    </Suspense>
  );
}
