import type { NextRequest, NextResponse } from "next/server";
import { GUEST_COOKIE } from "./early-auth";
import { SESSION_COOKIE } from "./landing-redirect";

/** Mark a page load without a session cookie, so the page's first
 *  `/auth/me` (lib/early-auth.ts) can answer itself instead of asking the
 *  server for a sure 401.
 *
 *  The session cookie is httpOnly; this one is readable and carries nothing
 *  but "no session cookie came along". It is cleared on the first page load
 *  that brings a session again — a sign-in in the same tab keeps it until
 *  then, which is harmless: only the very first `/auth/me` of a page load
 *  reads it, every later one asks the server. */
export function markGuest(req: NextRequest, res: NextResponse): NextResponse {
  if (req.cookies.has(SESSION_COOKIE)) {
    if (req.cookies.has(GUEST_COOKIE)) res.cookies.delete(GUEST_COOKIE);
  } else if (req.cookies.get(GUEST_COOKIE)?.value !== "1") {
    res.cookies.set(GUEST_COOKIE, "1", { path: "/", sameSite: "lax" });
  }
  return res;
}
