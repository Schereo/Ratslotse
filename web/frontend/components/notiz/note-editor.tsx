"use client";

/* The notes editor: formatted while you type (Tims Wunsch 23.11.2026: „die
   notizen schon direkt formatiert gerendert"), stored as plain text with a
   little Markdown (`lib/note-markdown.ts` says why and how).

   TipTap 3 with only what a note needs: paragraphs, two sizes of heading,
   bold, italic, three kinds of list, and references to a page of a document
   (`doc-ref.tsx`). No quotes, code or free links — every node here must have
   a line in the text format, or it would be lost on the way back. No hard line break either (Shift+Enter): one line is one paragraph.

   Headings are levels 1 and 2 (`#`, `##`, ⌘⌥1/2 — what people know) but
   render as h3/h4: the card around the note is already an h2, and an h1
   inside it would break the page's outline.

   With `collab` it edits a SHARED note: the content is a Yjs document kept
   in step by `lib/shared-note-live.ts`, other people's cursors and names
   show (CollaborationCaret), undo is Yjs's own (StarterKit's is off — two
   histories would fight). `value`/`onChange` are then not used.

   Loaded on demand by `note-field.tsx`; nothing of this reaches a page
   without an unlocked note. */

import { useEffect, useRef, useState } from "react";
import { EditorContent, mergeAttributes, useEditor, useEditorState, type Editor, type JSONContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { Heading } from "@tiptap/extension-heading";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import { Placeholder } from "@tiptap/extensions";
import Collaboration from "@tiptap/extension-collaboration";
import CollaborationCaret from "@tiptap/extension-collaboration-caret";
import type * as Y from "yjs";
import type { Awareness } from "y-protocols/awareness";
import { Bold, Heading1, Heading2, Italic, List, ListChecks, ListOrdered, Paperclip, type LucideIcon } from "lucide-react";
import { DocRefNode, DocRefPicker } from "@/components/notiz/doc-ref";
import { NOTE_LIMIT, NoteLimit } from "@/lib/note-limit";
import type { NoteDocument } from "@/lib/doc-ref";
import { parseNote, serializeNote, type NoteNode } from "@/lib/note-markdown";
import { cn } from "@/lib/utils";

export interface NoteEditorProps {
  id: string;
  /** Für Screenreader: was in das Feld gehört. */
  label: string;
  value: string;
  onChange: (text: string) => void;
  onBlur?: () => void;
  disabled?: boolean;
  /** Mindesthöhe in Zeilen. */
  rows?: number;
  placeholder?: string;
  className?: string;
  /** Die Unterlagen der Seite, auf die die Notiz verweisen kann; ohne sie
   *  kein Knopf „Unterlage verweisen“. */
  documents?: NoteDocument[];
  /** Eine gemeinsame Notiz: Yjs-Dokument und Anwesenheit statt `value`. */
  collab?: NoteCollab;
}

export interface NoteCollab {
  doc: Y.Doc;
  awareness: Awareness;
  user: { name: string; color: string };
  /** Erst nach dem ersten Abgleich wird `seed` eingesetzt — und nur in ein leeres Dokument. */
  synced: boolean;
  /** Markdown-Text, mit dem eine neue gemeinsame Notiz beginnt (die eigene Notiz). */
  seed?: string;
}

const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);
const MOD = MAC ? "⌘" : "Strg+";

type Action = {
  key: string;
  label: string; shortcut: string; icon: LucideIcon;
  run: (e: Editor) => boolean;
  active: (e: Editor) => boolean;
  /** Beginnt eine neue Gruppe in der Leiste. */
  group?: boolean;
};

const ALT = MAC ? "⌥" : "Alt+";

// Die Kürzel sind TipTaps eigene — dieselben wie in Google Docs und Notion.
const ACTIONS: Action[] = [
  { key: "h1", label: "Überschrift", shortcut: `${MOD}${ALT}1`, icon: Heading1,
    run: (e) => e.chain().focus().toggleHeading({ level: 1 }).run(), active: (e) => e.isActive("heading", { level: 1 }) },
  { key: "h2", label: "Zwischenüberschrift", shortcut: `${MOD}${ALT}2`, icon: Heading2,
    run: (e) => e.chain().focus().toggleHeading({ level: 2 }).run(), active: (e) => e.isActive("heading", { level: 2 }) },
  { key: "bold", group: true, label: "Fett", shortcut: `${MOD}B`, icon: Bold, run: (e) => e.chain().focus().toggleBold().run(),
    active: (e) => e.isActive("bold") },
  { key: "italic", label: "Kursiv", shortcut: `${MOD}I`, icon: Italic, run: (e) => e.chain().focus().toggleItalic().run(),
    active: (e) => e.isActive("italic") },
  { key: "bulletList", label: "Aufzählung", shortcut: `${MOD}⇧8`, icon: List, group: true,
    run: (e) => e.chain().focus().toggleBulletList().run(), active: (e) => e.isActive("bulletList") },
  { key: "orderedList", label: "Nummerierte Liste", shortcut: `${MOD}⇧7`, icon: ListOrdered,
    run: (e) => e.chain().focus().toggleOrderedList().run(), active: (e) => e.isActive("orderedList") },
  { key: "taskList", label: "Checkliste", shortcut: `${MOD}⇧9`, icon: ListChecks,
    run: (e) => e.chain().focus().toggleTaskList().run(), active: (e) => e.isActive("taskList") },
];

/** Ebene 1 und 2 wie in Markdown, im Dokument h3 und h4 (s. oben). Beim
 *  Einfügen werden h1/h2 und h3/h4 zu den beiden Größen. */
const NoteHeading = Heading.extend({
  parseHTML() {
    return [1, 2, 3, 4].map((h) => ({ tag: `h${h}`, attrs: { level: h % 2 === 1 ? 1 : 2 } }));
  },
  renderHTML({ node, HTMLAttributes }) {
    return [`h${node.attrs.level === 2 ? 4 : 3}`, mergeAttributes(this.options.HTMLAttributes, HTMLAttributes), 0];
  },
});

/** Put a stored text into the field. Not a step to undo: ⌘Z right after
 *  loading emptied the field, and an empty note is deleted. */
function showLoaded(editor: Editor, text: string) {
  editor.chain().setMeta("addToHistory", false)
    .setContent(parseNote(text) as JSONContent, { emitUpdate: false }).run();
}

export default function NoteEditor({ id, label, value, onChange, onBlur, disabled, rows = 5, placeholder, className,
  documents, collab }: NoteEditorProps) {
  const [picking, setPicking] = useState(false);
  const [full, setFull] = useState(false);
  const seeded = useRef(false);
  // Was das Feld zuletzt gemeldet hat: Kommt genau das als `value` zurück,
  // ist es das eigene Echo und kein neuer Stand (Laden, „übernehmen").
  const last = useRef(value);
  // Reported, but not yet back as `value`. On a slow device the echo of one
  // letter arrives after the next one is typed; taken for a new text it put the
  // field back and swallowed that letter („Schifffart“, seen in Firefox).
  const underway = useRef<string[]>([]);
  const onChangeRef = useRef(onChange);
  const onBlurRef = useRef(onBlur);
  useEffect(() => { onChangeRef.current = onChange; onBlurRef.current = onBlur; });

  const editor = useEditor({
    // Nur im Browser geladen (`note-field.tsx`), also gleich zeichnen statt
    // erst leer und dann voll.
    immediatelyRender: true,
    shouldRerenderOnTransaction: false,
    extensions: [
      NoteHeading.configure({ levels: [1, 2] }),
      StarterKit.configure({
        heading: false, blockquote: false, codeBlock: false, code: false, strike: false, horizontalRule: false,
        hardBreak: false, link: false, underline: false, dropcursor: false,
        // Kein Leer-Absatz hinter einer Liste am Ende: Er stünde als Leerzeile im Text.
        trailingNode: false,
        // Gemeinsam: Rückgängig übernimmt Yjs (nur die eigenen Schritte).
        ...(collab ? { undoRedo: false as const } : {}),
      }),
      ...(collab ? [
        Collaboration.configure({ document: collab.doc }),
        CollaborationCaret.configure({ provider: { awareness: collab.awareness }, user: collab.user }),
      ] : []),
      DocRefNode,
      TaskList,
      TaskItem.configure({
        nested: true,
        a11y: { checkboxLabel: (node) => `Aufgabe: ${node.textContent || "leer"}` },
      }),
      Placeholder.configure({ placeholder: placeholder ?? "" }),
      // Die Grenze des Servers liegt beim Geheimtext (16 KB).
      NoteLimit.configure({ onFull: () => setFull(true) }),
    ],
    ...(collab ? {} : { content: parseNote(value) as JSONContent }),
    editable: !disabled,
    editorProps: {
      attributes: {
        id, role: "textbox", "aria-multiline": "true", "aria-label": label,
        class: cn("notiz-editor min-h-[var(--zeilen)] max-h-[70vh] overflow-y-auto px-3 pb-2 text-base leading-relaxed maus:text-sm focus-visible:outline-none",
          // Together: room for the name above the other person's cursor in the first line.
          collab ? "pt-4" : "pt-2"),
        style: `--zeilen: calc(${rows} * 1.625em + 1rem)`,
      },
      // A pasted table loses its cells (no table in the format); without a
      // space their contents grew together („Kosten12.000 €“). A line break is
      // not in the format either, a line is a paragraph: the address out of a
      // mail became one line. `output` is a block to ProseMirror's parser and,
      // unlike `div`, does not close the surrounding `p` in the browser's.
      // The space is for a break inside bold text, where the parser does not split.
      transformPastedHTML: (html) => html.replace(/<\/t[dh]>/gi, " $&").replace(/<br\b[^>]*>\s*/gi, " <output></output>"),
    },
    onUpdate: ({ editor: e }) => {
      setFull(false);
      if (collab) return;
      const text = serializeNote(e.getJSON() as NoteNode);
      last.current = text;
      underway.current = [...underway.current.slice(-99), text];
      onChangeRef.current(text);
    },
    onBlur: () => onBlurRef.current?.(),
  }, [collab?.doc]);

  useEffect(() => {
    if (collab || !editor) return;
    const echo = underway.current.indexOf(value);
    if (echo >= 0) { underway.current = underway.current.slice(echo + 1); return; }
    if (value === last.current) return;
    underway.current = [];
    last.current = value;
    showLoaded(editor, value);
  }, [editor, value, collab]);

  // Eine neue gemeinsame Notiz beginnt mit der eigenen — einmal, nach dem
  // ersten Abgleich, und nur, wenn noch niemand etwas geschrieben hat.
  useEffect(() => {
    if (!editor || !collab?.synced || !collab.seed?.trim() || seeded.current) return;
    seeded.current = true;
    if (editor.isEmpty) showLoaded(editor, collab.seed);
  }, [editor, collab?.synced, collab?.seed]);

  useEffect(() => { editor?.setEditable(!disabled, false); }, [editor, disabled]);

  const active = useEditorState({
    editor,
    selector: ({ editor: e }) => (e ? Object.fromEntries(ACTIONS.map((a) => [a.key, a.active(e)])) : {}),
  }) ?? {};

  const buttons: Button[] = ACTIONS.map((a) => ({
    key: a.key, label: a.label, title: `${a.label} (${a.shortcut})`, icon: a.icon, group: a.group,
    pressed: !!active[a.key], onClick: () => { if (editor) a.run(editor); },
  }));
  if (documents?.length) {
    buttons.push({ key: "docRef", label: "Unterlage verweisen", title: "Unterlage oder Seite verweisen",
      icon: Paperclip, group: true, pressed: picking, onClick: () => setPicking((p) => !p) });
  }

  return (
    <div className={cn("rounded-xl border border-input bg-background focus-within:ring-2 focus-within:ring-ring", className)}>
      <Leiste buttons={buttons} disabled={disabled || !editor} controls={id} />
      {picking && documents?.length ? (
        <DocRefPicker documents={documents} onClose={() => { setPicking(false); editor?.commands.focus(); }}
          onInsert={(ref) => {
            setPicking(false);
            // Ohne angehängtes Leerzeichen: ProseMirror bricht Leerzeichen um
            // (`break-spaces`), und hinter einem Chip am Zeilenende stand
            // sonst eine leere Zeile.
            editor?.chain().focus().insertContent({ type: "docRef", attrs: { ...ref } }).run();
          }} />
      ) : null}
      <EditorContent editor={editor} />
      {full && (
        <p className="border-t border-border px-3 py-1.5 text-meta text-amber-700 dark:text-amber-300" role="status">
          Mehr als {NOTE_LIMIT.toLocaleString("de-DE")} Zeichen passen nicht in eine Notiz.
        </p>
      )}
    </div>
  );
}

type Button = {
  key: string; label: string; title: string; icon: LucideIcon; group?: boolean;
  pressed: boolean; onClick: () => void;
};

/** Eine Werkzeugleiste ist EIN Halt für die Tab-Taste, die Pfeile wandern
 *  darin (WAI-ARIA „Toolbar"). */
function Leiste({ buttons, disabled, controls }: { buttons: Button[]; disabled?: boolean; controls: string }) {
  const bar = useRef<HTMLDivElement>(null);
  const [focusIdx, setFocusIdx] = useState(0);
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.target instanceof HTMLElement && e.target.closest("[data-leiste-knopf]") == null) return;
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    let next: number | null = null;
    if (step) next = (focusIdx + step + buttons.length) % buttons.length;
    if (e.key === "Home") next = 0;
    if (e.key === "End") next = buttons.length - 1;
    if (next === null) return;
    e.preventDefault();
    setFocusIdx(next);
    bar.current?.querySelectorAll<HTMLButtonElement>("[data-leiste-knopf]")[next]?.focus();
  };
  const groups: { b: Button; i: number }[][] = [];
  buttons.forEach((b, i) => {
    if (b.group || !groups.length) groups.push([]);
    groups[groups.length - 1].push({ b, i });
  });
  return (
    // Umgebrochen wird nach Gruppen (Überschriften · Schrift · Listen · Verweis),
    // nicht Knopf für Knopf: Acht Knöpfe à 44 px passen auf kein Telefon in
    // eine Zeile, und ein Strich am Zeilenende trennte nichts mehr. Striche
    // daher nur an der Maus, wo alles in eine Zeile passt (36 px, Designsprache).
    <div ref={bar} role="toolbar" aria-label="Formatierung" aria-controls={controls} onKeyDown={onKey}
      className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-b border-border px-1 py-1 desk:gap-x-0">
      {groups.map((group, g) => (
        <div key={g} className={cn("flex items-center gap-0.5", g > 0 && "desk:ml-1 desk:border-l desk:border-border desk:pl-1")}>
          {group.map(({ b, i }) => {
            const Icon = b.icon;
            return (
              <button key={b.key} type="button" data-leiste-knopf="" disabled={disabled} tabIndex={i === focusIdx ? 0 : -1}
                aria-label={b.label} aria-pressed={b.pressed} title={b.title}
                // Der Knopf darf dem Feld weder Fokus noch Auswahl nehmen.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => { setFocusIdx(i); b.onClick(); }}
                className={cn("inline-flex h-11 w-11 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50 desk:h-9 desk:w-9",
                  b.pressed && "bg-primary/[0.1] text-primary hover:bg-primary/[0.14] hover:text-primary")}>
                <Icon className="h-4 w-4" aria-hidden />
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}
