/* The length limit of a note — for what someone types or pastes here, never
   for what arrives.

   TipTap's CharacterCount blocks EVERY transaction that crosses the limit. In
   a shared note that is also the sync from the others: two people reach 8,000
   characters together, the third opens an empty field, and their first
   keystroke deletes the text for everyone (found 23.12.2026). Loading a note
   that is longer (written in the app) cut its beginning off, just as silently. */

import { Extension } from "@tiptap/core";
import { isHistoryTransaction } from "@tiptap/pm/history";
import { Slice, type Node } from "@tiptap/pm/model";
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

/** As much of a pasted slice as `room` characters allow. Cut before it goes in:
 *  cutting afterwards adds a second step, and in a shared note the plugin with
 *  the others' cursors looks that step up in the text from before the paste —
 *  „Position … out of range“, and nothing arrived at all (12/2026). */
export function cutPaste(slice: Slice, room: number): Slice {
  const { content } = slice;
  const length = (to: number) => content.textBetween(0, to, undefined, " ").length;
  if (length(content.size) <= room) return slice;
  if (room <= 0) return Slice.empty;
  let [from, to] = [0, content.size];
  while (to - from > 1) {
    const mid = (from + to) >> 1;
    if (length(mid) <= room) from = mid; else to = mid;
  }
  // Not through the middle of an emoji.
  if (/[\uD800-\uDBFF]$/.test(content.textBetween(0, from, undefined, " "))) from -= 1;
  const cut = content.cut(0, from);
  const open = Slice.maxOpen(cut, false);
  return new Slice(cut, Math.min(slice.openStart, open.openStart), open.openEnd);
}

export const NoteLimit = Extension.create<{ onFull: () => void }>({
  name: "noteLimit",
  addOptions: () => ({ onFull: () => {} }),
  addProseMirrorPlugins() {
    const { onFull } = this.options;
    return [new Plugin({
      key: new PluginKey("noteLimit"),
      props: {
        transformPasted: (slice, view) => {
          if (view.dragging) return slice; // Moved, not added.
          const { doc, selection } = view.state;
          const cut = cutPaste(slice, NOTE_LIMIT - size(doc) + chars(doc, selection.from, selection.to));
          if (cut !== slice) queueMicrotask(onFull);
          return cut;
        },
      },
      filterTransaction: (tr, state) => {
        if (!tr.docChanged || arrives(tr)) return true;
        const next = size(tr.doc);
        const before = size(state.doc);
        if (next <= NOTE_LIMIT || next <= before) return true;
        queueMicrotask(onFull);
        // As much of a pasted text as fits; a note that is full already takes none.
        // Together it is all or nothing here, see `cutPaste`.
        return !!tr.getMeta("paste") && before < NOTE_LIMIT && !ySyncPluginKey.getState(state)
          && trimPaste(tr, changeStart(tr), next - NOTE_LIMIT);
      },
    })];
  },
});
