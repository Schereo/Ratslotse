/**
 * The little Markdown of a person's own text (`scripts/person_statement.py`):
 * paragraphs, headings, lists, bold, italic, links. Parsed into plain data —
 * no HTML is ever read or produced, so the text cannot bring any along.
 */
export type Inline =
  | { kind: "text"; text: string }
  | { kind: "bold" | "italic"; children: Inline[] }
  | { kind: "link"; href: string; children: Inline[] };

export type Block =
  | { kind: "heading"; content: Inline[] }
  /** One entry per line: a line break in the mail stays one on the page. */
  | { kind: "paragraph"; lines: Inline[][] }
  | { kind: "bullets" | "numbers"; items: Inline[][] };

const INLINE = /\*\*(\S(?:.*?\S)?)\*\*(?!\*)|\*(\S(?:[^*]*?\S)?)\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/;

export function parseInline(text: string): Inline[] {
  const m = INLINE.exec(text);
  if (!m) return text ? [{ kind: "text", text }] : [];
  const [all, bold, italic, label, href] = m;
  const hit: Inline = bold !== undefined ? { kind: "bold", children: parseInline(bold) }
    : italic !== undefined ? { kind: "italic", children: parseInline(italic) }
    : { kind: "link", href, children: parseInline(label) };
  return [...parseInline(text.slice(0, m.index)), hit, ...parseInline(text.slice(m.index + all.length))];
}

const LINES: { kind: Block["kind"]; re: RegExp }[] = [
  { kind: "heading", re: /^#{1,6}\s+(.+)$/ },
  { kind: "bullets", re: /^\s*[-*+]\s+(.+)$/ },
  { kind: "numbers", re: /^\s*\d+[.)]\s+(.+)$/ },
];

export function parseMarkdown(text: string): Block[] {
  const out: Block[] = [];
  let open = false; // does the next line continue the last block?
  for (const line of text.replace(/\r\n/g, "\n").split("\n")) {
    if (!line.trim()) { open = false; continue; }
    const hit = LINES.find((l) => l.re.test(line));
    const kind = hit?.kind ?? "paragraph";
    const content = parseInline(hit ? (hit.re.exec(line) as RegExpExecArray)[1].trim() : line.trim());
    const last = out[out.length - 1];
    if (kind === "heading") out.push({ kind, content });
    else if (kind === "paragraph") {
      if (open && last?.kind === kind) last.lines.push(content);
      else out.push({ kind, lines: [content] });
    } else if (last?.kind === kind) last.items.push(content); // blank lines between items do not split a list
    else out.push({ kind, items: [content] });
    open = true;
  }
  return out;
}
