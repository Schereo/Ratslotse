import { FollowingShell } from "@/components/following/shell";

/** One frame around `/topics`, `/topics/vorgaenge`, `/abos` and `/bookmarks`. */
export default function FollowingLayout({ children }: { children: React.ReactNode }) {
  return <FollowingShell>{children}</FollowingShell>;
}
