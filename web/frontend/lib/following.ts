// "Was du verfolgst": one page with four tabs (flag `bescheid`). The addresses
// are the old ones — mails, the app and bookmarks know them. The tab bar of the
// page and the submenu of the sidebar read this same list.

export type FollowingKey = "topics" | "committees" | "matters" | "saved";

export const FOLLOWING_SECTIONS: readonly { key: FollowingKey; label: string; href: string }[] = [
  { key: "topics", label: "Themen", href: "/topics" },
  { key: "committees", label: "Gremien", href: "/abos" },
  { key: "matters", label: "Vorgänge", href: "/topics/vorgaenge" },
  { key: "saved", label: "Gemerkt", href: "/bookmarks" },
];

/** The tab an address belongs to; the longest match wins ("/topics/vorgaenge"). */
export function followingSection(pathname: string): FollowingKey | null {
  const hit = [...FOLLOWING_SECTIONS]
    .sort((a, b) => b.href.length - a.href.length)
    .find((s) => pathname === s.href || pathname.startsWith(`${s.href}/`));
  return hit?.key ?? null;
}
