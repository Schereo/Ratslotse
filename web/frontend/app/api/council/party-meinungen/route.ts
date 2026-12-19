// Direct passthrough for the LLM-backed "Das sagen die Parteien" endpoint.
//
// The catch-all next.config rewrite (/api/:path*) uses http-proxy with a fixed
// 30s timeout: whenever GPT-6 Luna takes longer than 30s (large debate context
// or a retry), the proxy drops the socket with `Error: socket hang up` (500).
// A dedicated Node route handler uses undici `fetch` without the 30s rewrite
// cutoff and forwards client aborts (`req.signal`) cleanly to FastAPI.

import type { NextRequest } from "next/server";
import { BodyTooLargeError, bodyTooLargeResponse, readLimitedBody } from "@/lib/request-body";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";
// PartyOpinionsBody carries only question (<=300), answer_id (<=64) and <=20 IDs.
const MAX_BODY_BYTES = 32 * 1024;

export async function POST(req: NextRequest) {
  let body: string;
  try {
    body = await readLimitedBody(req, MAX_BODY_BYTES);
  } catch (err) {
    if (err instanceof BodyTooLargeError) return bodyTooLargeResponse();
    throw err;
  }
  const auth = req.headers.get("authorization");
  const client = req.headers.get("x-client");

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}/api/council/party-meinungen`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        cookie: req.headers.get("cookie") ?? "",
        ...(auth ? { authorization: auth } : {}),
        ...(client ? { "x-client": client } : {}),
      },
      body,
      signal: req.signal,
    });
  } catch (err) {
    if (req.signal.aborted) {
      return new Response(null, { status: 499 });
    }
    const detail = err instanceof Error ? err.message : "Backend nicht erreichbar.";
    return Response.json({ detail }, { status: 502 });
  }

  const headers = new Headers({
    "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
  });
  const setCookies =
    typeof upstream.headers.getSetCookie === "function"
      ? upstream.headers.getSetCookie()
      : [];
  for (const cookie of setCookies) {
    headers.append("set-cookie", cookie);
  }
  const cacheControl = upstream.headers.get("cache-control");
  if (cacheControl) headers.set("cache-control", cacheControl);

  return new Response(upstream.body, {
    status: upstream.status,
    headers,
  });
}
