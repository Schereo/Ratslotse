import { Fragment } from "react";
import { parseMarkdown, type Inline } from "@/lib/plain-markdown";

function Teile({ parts }: { parts: Inline[] }) {
  return parts.map((p, i) => {
    if (p.kind === "text") return <Fragment key={i}>{p.text}</Fragment>;
    if (p.kind === "link") {
      return <a key={i} href={p.href} target="_blank" rel="noopener noreferrer nofollow ugc" className="textlink"><Teile parts={p.children} /></a>;
    }
    const Betont = p.kind === "bold" ? "strong" : "em";
    return <Betont key={i} className={p.kind === "bold" ? "font-semibold" : undefined}><Teile parts={p.children} /></Betont>;
  });
}

/** A person's own text with its formatting (`lib/plain-markdown.ts`). */
export function Formatted({ text }: { text: string }) {
  return (
    <div className="max-w-[70ch] space-y-3 text-lese text-foreground [overflow-wrap:anywhere]">
      {parseMarkdown(text).map((b, i) => {
        if (b.kind === "heading") return <h3 key={i} className="pt-1 font-display text-quelle font-bold"><Teile parts={b.content} /></h3>;
        if (b.kind === "paragraph") {
          return <p key={i}>{b.lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}<Teile parts={l} /></Fragment>)}</p>;
        }
        const Liste = b.kind === "bullets" ? "ul" : "ol";
        return (
          <Liste key={i} className={b.kind === "bullets" ? "list-disc space-y-1 pl-5" : "list-decimal space-y-1 pl-5"}>
            {b.items.map((it, j) => <li key={j}><Teile parts={it} /></li>)}
          </Liste>
        );
      })}
    </div>
  );
}
