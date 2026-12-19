import { describe, expect, it } from "vitest";
import { BodyTooLargeError, bodyTooLargeResponse, readLimitedBody } from "./request-body";

function streamingRequest(chunks: Uint8Array[], headers: Record<string, string> = {}): Request {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const c of chunks) controller.enqueue(c);
      controller.close();
    },
  });
  const init: RequestInit & { duplex: "half" } = {
    method: "POST",
    headers,
    body: stream,
    duplex: "half",
  };
  return new Request("http://localhost/api/council/ask", init);
}

describe("readLimitedBody", () => {
  it("reads a normal UTF-8 JSON body within the limit", async () => {
    const payload = JSON.stringify({ question: "Was beschließt der Rat für Straßen?" });
    const req = new Request("http://localhost/api/council/ask", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: payload,
    });
    await expect(readLimitedBody(req, 1024)).resolves.toBe(payload);
  });

  it("rejects oversized or malformed Content-Length before reading the stream", async () => {
    for (const value of ["2048", "-1", "abc", "10, 20"]) {
      const req = streamingRequest([new Uint8Array(10)], { "content-length": value });
      await expect(readLimitedBody(req, 1024)).rejects.toBeInstanceOf(BodyTooLargeError);
      expect(req.bodyUsed).toBe(false);
    }
  });

  it("rejects chunked streams without Content-Length as soon as bytes exceed the limit", async () => {
    const chunk = new Uint8Array(600).fill(65);
    const req = streamingRequest([chunk, chunk]);
    await expect(readLimitedBody(req, 1000)).rejects.toBeInstanceOf(BodyTooLargeError);
  });

  it("builds a 413 JSON response", async () => {
    const res = bodyTooLargeResponse();
    expect(res.status).toBe(413);
    await expect(res.json()).resolves.toEqual({ detail: "Anfrage zu groß." });
  });
});
