/* The length limit of a note — for what someone types or pastes here, never
   for what arrives.

   TipTap's CharacterCount blocks EVERY transaction that crosses the limit. In
   a shared note that is also the sync from the others: two people reach 8,000
   characters together, the third opens an empty field, and their first
   keystroke deletes the text for everyone (found 23.12.2026). Loading a note
   that is longer (written in the app) cut its beginning off, just as silently. */

import { Extension } from "@tiptap/core";
import { isHistoryTransaction } from "@tiptap/pm/history";
import type { Node } from "@tiptap/pm/model";
import { Plugin, PluginKey, type Transaction } from "@tiptap/pm/state";
import { ySyncPluginKey } from "@tiptap/y-tiptap";

export const NOTE_LIMIT = 8000;

const chars = (doc: Node, from: number, to: number) => doc.textBetween(from, to, undefined, " ").length;
const size = (doc: Node) => chars(doc, 0, doc.content.size);

/** The others' changes and undo come through y-sync, undo in a note of one's
 *  own through the history; loading a state sets `preventUpdate`
 *  (`setContent` with `emitUpdate: false`). */
const arrives = (tr: Transaction) =>
  !!tr.getMeta(ySyncPluginKey) || isHistoryTransaction(tr) || !!tr.getMeta("preventUpdate");

/** Where the change begins. Not the mapped cursor: a heading or a list pasted
 *  at the start of a paragraph replaces the paragraph's opening too, and the
 *  cursor from before then maps to the end of what was pasted. */
function changeStart(tr: Transaction): number {
  let start = tr.doc.content.size;
  tr.mapping.maps.forEach((map, i) => map.forEach((_from, _to, newStart) => {
    start = Math.min(start, tr.mapping.slice(i + 1).map(newStart, -1));
  }));
  return start;
}

/** Cut what is too much off the end of the pasted text — and never more than
 *  that: what stood there before is not the paste's to delete. */
function trimPaste(tr: Transaction, start: number, excess: number): boolean {
  const end = tr.selection.$head.pos;
  if (end <= start || chars(tr.doc, start, end) < excess) return false;
  let [from, to] = [start, end];
  // The last position from which on enough characters go.
  while (to - from > 1) {
    const mid = (from + to) >> 1;
    if (chars(tr.doc, mid, end) >= excess) from = mid; else to = mid;
  }
  tr.delete(from, end);
  return size(tr.doc) <= NOTE_LIMIT;
}

export const NoteLimit = Extension.create<{ onFull: () => void }>({
  name: "noteLimit",
  addOptions: () => ({ onFull: () => {} }),
  addProseMirrorPlugins() {
    const { onFull } = this.options;
    return [new Plugin({
      key: new PluginKey("noteLimit"),
      filterTransaction: (tr, state) => {
        if (!tr.docChanged || arrives(tr)) return true;
        const next = size(tr.doc);
        const before = size(state.doc);
        if (next <= NOTE_LIMIT || next <= before) return true;
        queueMicrotask(onFull);
        // As much of a pasted text as fits; a note that is full already takes none.
        return !!tr.getMeta("paste") && before < NOTE_LIMIT
          && trimPaste(tr, changeStart(tr), next - NOTE_LIMIT);
      },
    })];
  },
});
