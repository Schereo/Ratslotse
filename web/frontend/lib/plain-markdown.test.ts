import { expect, it } from "vitest";
import { parseMarkdown } from "./plain-markdown";

it("reads paragraphs, line breaks, headings and lists", () => {
  expect(parseMarkdown("## Wofür\nZeile 1\nZeile 2\n\nNeuer Absatz\n- eins\n\n- zwei\n1. drei")).toEqual([
    { kind: "heading", content: [{ kind: "text", text: "Wofür" }] },
    { kind: "paragraph", lines: [[{ kind: "text", text: "Zeile 1" }], [{ kind: "text", text: "Zeile 2" }]] },
    { kind: "paragraph", lines: [[{ kind: "text", text: "Neuer Absatz" }]] },
    { kind: "bullets", items: [[{ kind: "text", text: "eins" }], [{ kind: "text", text: "zwei" }]] },
    { kind: "numbers", items: [[{ kind: "text", text: "drei" }]] },
  ]);
});

it("nests emphasis and links only to http(s)", () => {
  expect(parseMarkdown("**fett und *kursiv*** [hier](https://example.org/a)")).toEqual([{ kind: "paragraph", lines: [[
    { kind: "bold", children: [{ kind: "text", text: "fett und " }, { kind: "italic", children: [{ kind: "text", text: "kursiv" }] }] },
    { kind: "text", text: " " },
    { kind: "link", href: "https://example.org/a", children: [{ kind: "text", text: "hier" }] },
  ]] }]);
  const bad = "[klick](javascript:alert(1)) <img src=x onerror=alert(1)>";
  expect(parseMarkdown(bad)).toEqual([{ kind: "paragraph", lines: [[{ kind: "text", text: bad }]] }]);
  expect(parseMarkdown("2 * 3 * 4")).toEqual([{ kind: "paragraph", lines: [[{ kind: "text", text: "2 * 3 * 4" }]] }]);
});
