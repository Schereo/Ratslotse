/* `@/lib/page-image` inside the app's embedded notes: the same surface, but
   the picture comes through the app (`nativeFetch`, binary) — the endpoint
   wants an account, and the page has no session. Kept as object URLs like on
   the web, so paging back costs nothing. */

import { useEffect, useState } from "react";
import { nativeFetch } from "../bridge";

export type PageWidth = 320 | 640 | 1280;

const MAX = 40;
const cache = new Map<string, Promise<string>>();

export function pageImagePath(documentId: number, page: number, width: PageWidth = 640): string {
  return `/council/documents/${documentId}/page/${page}?w=${width}`;
}

export function pageImage(documentId: number, page: number, width: PageWidth = 640): Promise<string> {
  const key = `${documentId}:${page}:${width}`;
  const hit = cache.get(key);
  if (hit) {
    cache.delete(key);
    cache.set(key, hit);
    return hit;
  }
  const p = nativeFetch("GET", pageImagePath(documentId, page, width), null, true).then((r) => {
    if (r.status !== 200) throw new Error(String(r.status));
    const bytes = Uint8Array.from(atob(r.body), (c) => c.charCodeAt(0));
    return URL.createObjectURL(new Blob([bytes], { type: r.contentType ?? "image/webp" }));
  });
  p.catch(() => cache.delete(key));
  cache.set(key, p);
  while (cache.size > MAX) {
    const [old, url] = cache.entries().next().value as [string, Promise<string>];
    cache.delete(old);
    void url.then((u) => URL.revokeObjectURL(u), () => {});
  }
  return p;
}

export type PageImageState = { src: string | null; state: "idle" | "loading" | "done" | "error" };

export function usePageImage(documentId: number | null, page: number | null, width: PageWidth = 640): PageImageState {
  const [s, setS] = useState<PageImageState>({ src: null, state: "idle" });
  useEffect(() => {
    if (!documentId || !page) {
      setS({ src: null, state: "idle" });
      return;
    }
    let gone = false;
    setS((alt) => ({ src: alt.src, state: "loading" }));
    pageImage(documentId, page, width).then(
      (src) => { if (!gone) setS({ src, state: "done" }); },
      () => { if (!gone) setS({ src: null, state: "error" }); });
    return () => { gone = true; };
  }, [documentId, page, width]);
  return s;
}
