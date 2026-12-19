// Bounded request body reader for Next.js API route handlers.
//
// Route handlers that forward JSON bodies to FastAPI run before authentication
// or backend schema limits. Checking `Content-Length` upfront and capping
// streamed chunks prevents buffering arbitrary payloads in Node memory.

export class BodyTooLargeError extends Error {
  constructor() {
    super("Anfrage zu groß.");
    this.name = "BodyTooLargeError";
  }
}

export function bodyTooLargeResponse(): Response {
  return Response.json({ detail: "Anfrage zu groß." }, { status: 413 });
}

export async function readLimitedBody(req: Request, maxBytes: number): Promise<string> {
  const contentLength = req.headers.get("content-length");
  if (contentLength !== null) {
    const trimmed = contentLength.trim();
    if (!/^\d+$/.test(trimmed) || Number(trimmed) > maxBytes) {
      throw new BodyTooLargeError();
    }
  }

  if (!req.body) return "";

  const reader = req.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel().catch(() => {});
        throw new BodyTooLargeError();
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }

  const combined = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder("utf-8").decode(combined);
}
