// Unbuffered SSE passthrough for the live "Aus den Ratsdebatten" endpoint.
//
// The catch-all next.config rewrite (/api/:path*) buffers upstream responses
// and drops sockets after 30s; a dedicated Node route handler streams the
// incremental `step`, `party` and `done` frames directly to the browser and
// forwards client aborts cleanly to FastAPI.

import type { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.text();
  const auth = req.headers.get("authorization");
  const client = req.headers.get("x-client");

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}/api/council/party-meinungen/stream`, {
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

  const headers = new Headers();
  const setCookies =
    typeof upstream.headers.getSetCookie === "function"
      ? upstream.headers.getSetCookie()
      : [];
  for (const cookie of setCookies) {
    headers.append("set-cookie", cookie);
  }

  if (!upstream.ok || !upstream.body) {
    headers.set("Content-Type", upstream.headers.get("Content-Type") ?? "application/json");
    return new Response(upstream.body, {
      status: upstream.status,
      headers,
    });
  }

  headers.set("Content-Type", "text/event-stream; charset=utf-8");
  headers.set("Cache-Control", "no-cache, no-transform");
  headers.set("X-Accel-Buffering", "no");

  return new Response(upstream.body, {
    status: upstream.status,
    headers,
  });
}
