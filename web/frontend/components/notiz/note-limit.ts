/* The length limit of a note — for what someone types or pastes here, never
   for what arrives.

   TipTap's CharacterCount blocks EVERY transaction that crosses the limit. In
   a shared note that is also the sync from the others: two people reach 8,000
   characters together, the third opens an empty field, and their first
   keystroke deletes the text for everyone (found 23.12.2026). Loading a note
   that is longer (written in the app) cut its beginning off, just as silently. */

import { Extension } from "@tiptap/core";
import type { Node } from "@tiptap/pm/model";
import { Plugin, PluginKey, type Transaction } from "@tiptap/pm/state";
import { ySyncPluginKey } from "@tiptap/y-tiptap";

export const NOTE_LIMIT = 8000;

const size = (doc: Node) => doc.textBetween(0, doc.content.size, undefined, " ").length;

/** The others' changes and undo come through y-sync; loading a state sets
 *  `preventUpdate` (`setContent` with `emitUpdate: false`). */
const arrives = (tr: Transaction) => !!tr.getMeta(ySyncPluginKey) || !!tr.getMeta("preventUpdate");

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
        if (next <= NOTE_LIMIT || next <= size(state.doc)) return true;
        queueMicrotask(onFull);
        if (!tr.getMeta("paste")) return false;
        // As much of the pasted text as fits.
        const end = tr.selection.$head.pos;
        tr.deleteRange(Math.max(0, end - (next - NOTE_LIMIT)), end);
        return size(tr.doc) <= NOTE_LIMIT;
      },
    })];
  },
});
