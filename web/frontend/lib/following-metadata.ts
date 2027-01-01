import "server-only";
import type { Metadata } from "next";
import { FOLLOWING_SECTIONS, type FollowingKey } from "./following";
import { loadAppConfig } from "./page-data";

/** The title of a tab of "Was du verfolgst" — or, without the flag `bescheid`,
 *  what the page at this address was called before. The flags come from the
 *  data cache: the title follows a switch within minutes. */
export async function followingMetadata(key: FollowingKey, before: Metadata): Promise<Metadata> {
  const config = await loadAppConfig();
  if (!config?.features?.includes("bescheid")) return before;
  const label = FOLLOWING_SECTIONS.find((s) => s.key === key)?.label;
  return { ...before, title: `${label} — Was du verfolgst` };
}
