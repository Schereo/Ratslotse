"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { mitRuecksprung } from "@/lib/public-routes";
import type { Topic } from "@/lib/types";

/** Following a topic by its name: does this account already, and where the
 *  button leads. `byMail`: a guest leaves an address right here
 *  (`components/follow-by-mail.tsx`) instead of going to `href`. */
export function useFollow(name: string): { signedIn: boolean; byMail: boolean; followed: boolean; href: string } {
  const { user } = useAuth();
  const byMail = useFeature("folgen-per-mail");
  const { data: topics } = useQuery({
    queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics"), enabled: !!user,
  });
  const wanted = name.trim().toLocaleLowerCase("de");
  const followed = !!topics?.some((t) => t.name.trim().toLocaleLowerCase("de") === wanted);
  const add = `/topics?neu=${encodeURIComponent(name)}`;
  return {
    signedIn: !!user, byMail: !user && byMail, followed,
    href: !user ? mitRuecksprung("/register", add) : followed ? "/topics" : add,
  };
}
