import { Fragment, Schema, Slice, type Node } from "@tiptap/pm/model";
import { EditorState, TextSelection } from "@tiptap/pm/state";
import { history, undo } from "@tiptap/pm/history";
import { describe, expect, it } from "vitest";
import { NOTE_LIMIT, NoteLimit, cutPaste } from "./note-limit";

/* The limit once deleted what others had written (23.12.2026). What counts
   here: whatever is refused or cut, the text from before stays complete. */

const schema = new Schema({ nodes: { doc: { content: "block+" }, paragraph: { group: "block", content: "text*" },
  heading: { group: "block", content: "text*", defining: true }, text: {} } });
const doc = (...zeilen: string[]) => schema.node("doc", null, zeilen.map((z) => schema.node("paragraph", null, z ? [schema.text(z)] : [])));

function feld(...zeilen: string[]) {
  const plugins = NoteLimit.config.addProseMirrorPlugins!.call({ options: { onFull: () => {} } } as never);
  let state = EditorState.create({ doc: doc(...zeilen), plugins: [...plugins, history()] });
  return {
    get text() { return state.doc.textBetween(0, state.doc.content.size, "\n"); },
    schreib: (t: string, pos = state.doc.content.size - 1) => { state = state.apply(state.tr.insertText(t, pos)); },
    fuegEin: (t: string[], pos: number) => {
      const d = doc(...t);
      state = state.apply(state.tr.setSelection(TextSelection.create(state.doc, pos)));
      state = state.apply(state.tr.replaceSelection(d.slice(1, d.content.size - 1)).setMeta("paste", true));
    },
    fuegEinKnoten: (knoten: Node[], pos: number) => {
      state = state.apply(state.tr.setSelection(TextSelection.create(state.doc, pos)));
      state = state.apply(state.tr.replaceSelection(new Slice(Fragment.from(knoten), 0, 1)).setMeta("paste", true));
    },
    leeren: () => { state = state.apply(state.tr.delete(1, state.doc.content.size - 1)); },
    zurueck: () => undo(state, (tr) => { state = state.apply(tr); }),
  };
}

describe("Höchstlänge einer Notiz", () => {
  it("nimmt von einem eingefügten Text, was passt, und lässt den alten stehen", () => {
    const f = feld(`Anfang ${"a".repeat(NOTE_LIMIT - 27)}`, "Ende");
    f.fuegEin(["erste", "zweite Zeile", "dritte Zeile"], 8);
    expect(f.text.replace(/\n/g, "").length).toBe(NOTE_LIMIT);
    expect(f.text.startsWith("Anfang erste")).toBe(true);
    expect(f.text).toContain("a".repeat(NOTE_LIMIT - 27));
    expect(f.text.endsWith("Ende")).toBe(true);
  });

  it("kürzt auch, was am Absatzanfang mit einer Überschrift beginnt", () => {
    const f = feld(`${"a".repeat(NOTE_LIMIT - 20)}`);
    f.fuegEinKnoten([schema.node("heading", null, [schema.text("Überschrift")]),
      schema.node("paragraph", null, [schema.text("und danach noch viel mehr Text")])], 1);
    expect(f.text.startsWith("Überschrift\nund danac")).toBe(true);
    expect(f.text.replace(/\n/g, "").length).toBe(NOTE_LIMIT);
    expect(f.text.endsWith("a".repeat(NOTE_LIMIT - 20))).toBe(true);
  });

  it("eine Notiz über der Grenze nimmt nichts an und verliert nichts", () => {
    const lang = `Anfang ${"b".repeat(NOTE_LIMIT + 500)}`;
    const f = feld(lang);
    f.fuegEin(["neu"], 8);
    f.fuegEin(["neu"], lang.length + 1);
    f.schreib("x");
    expect(f.text).toBe(lang);
  });

  it("Rückgängig holt auch einen Text über der Grenze zurück", () => {
    const lang = "c".repeat(NOTE_LIMIT + 500);
    const f = feld(lang);
    f.leeren();
    expect(f.text).toBe("");
    f.zurueck();
    expect(f.text).toBe(lang);
  });

  it("kürzt schon vor dem Einfügen, über Absätze hinweg und nicht mitten im Emoji", () => {
    const d = doc("erste", "zweite 🌳 Zeile", "dritte");
    const ganz = d.slice(1, d.content.size - 1);
    const text = (s: Slice) => s.content.textBetween(0, s.content.size, "|");
    expect(cutPaste(ganz, 100)).toBe(ganz);
    expect(text(cutPaste(ganz, 11))).toBe("erste|zweite");
    expect(text(cutPaste(ganz, 13))).toBe("erste|zweite ");
    expect(text(cutPaste(ganz, 14))).toBe("erste|zweite 🌳");
    expect(cutPaste(ganz, 0)).toBe(Slice.empty);
  });
});
