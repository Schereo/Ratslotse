import { TabLoading } from "@/components/following/tab-loading";

export default function Loading() {
  return <TabLoading rows={4} old={{ className: "mx-auto max-w-5xl", title: "w-36", note: "w-80" }} />;
}
