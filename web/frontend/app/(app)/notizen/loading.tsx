import { CardListSkeleton, Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div className="mx-auto max-w-3xl">
      <Skeleton className="h-36 w-full rounded-[18px]" />
      <div className="mt-6"><CardListSkeleton rows={4} /></div>
    </div>
  );
}
