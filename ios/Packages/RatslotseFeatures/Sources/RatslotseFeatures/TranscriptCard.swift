import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Mein Mitschrieb" for one item (flag `mitschrieb`): what happened, as one
/// saw it, and a text. Sealed on the device like the notes, and never the
/// official result — the minutes always come first on the course.
///
/// The note somebody prepared for the item stands above it: while the item is
/// debated, the questions from the day before are what one wants to read.
struct TranscriptCard: View {
    let model: AppModel
    let ksinr: Int
    let itemNumber: String
    /// The item's title as the council's system has it (`NoteUpload.title`).
    let title: String?
    var fieldHeight: CGFloat = 110
    var typing: (Bool) -> Void = { _ in }
    var outcomeChanged: (String?) -> Void = { _ in }

    private var targetKey: String { "\(ksinr)|\(itemNumber)" }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                Text("Mein Mitschrieb")
                    .font(RatsFont.title(19))
                    .foregroundStyle(RatsColor.text)
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                RatsLabel("Nur für dich", .lock, size: 11)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.muted)
            }
            if model.user == nil {
                Text("Mit einem Konto kannst du hier mitschreiben.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            } else {
                NotesLockGate(model: model, wofuer: "Punkt",
                              einleitung: "Halte fest, was bei diesem Punkt passiert ist. Nur du kannst es lesen.") { dk, keyVersion in
                    let prepared = model.noteDraft(targetKind: "agenda_item", targetKey: targetKey, title: title)
                    VStack(alignment: .leading, spacing: 14) {
                        PreparedNote(note: prepared, dk: dk, keyVersion: keyVersion, typing: typing)
                        TranscriptFields(
                            model: model,
                            note: model.noteDraft(targetKind: "agenda_item", targetKey: targetKey, title: title,
                                                  kind: NoteDraft.transcript),
                            dk: dk, keyVersion: keyVersion, fieldHeight: fieldHeight,
                            typing: typing, outcomeChanged: outcomeChanged)
                    }
                    .id("\(targetKey)|\(keyVersion)|\(title ?? "")")
                    // Not in `PreparedNote`: as long as there is no note it
                    // draws nothing, and nothing has no task.
                    .task(id: "\(targetKey)|\(keyVersion)|\(title ?? "")") { await prepared.oeffnen(dk: dk, keyVersion: keyVersion) }
                }
            }
        }
        .ratsCard()
    }
}

private struct TranscriptFields: View {
    let model: AppModel
    @State var note: NoteDraft
    let dk: Data
    let keyVersion: Int
    let fieldHeight: CGFloat
    let typing: (Bool) -> Void
    let outcomeChanged: (String?) -> Void

    @Environment(\.dynamicTypeSize) private var typeSize

    private static let choices = ["accepted", "rejected", "postponed", "noted"]
    private var columns: [GridItem] {
        Array(repeating: GridItem(.flexible(), spacing: 8), count: typeSize.isAccessibilitySize ? 1 : 2)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            LazyVGrid(columns: columns, spacing: 8) {
                ForEach(Self.choices, id: \.self) { choice in button(choice) }
            }
            .disabled(!note.geladen)
            NoteEditor(note: note, dk: dk, keyVersion: keyVersion,
                       placeholder: "Was wurde gesagt, was ist offen?", minHeight: fieldHeight, typing: typing)
        }
        .sensoryFeedback(.selection, trigger: note.document.outcome)
        .onChange(of: note.document.outcome) { _, now in outcomeChanged(now) }
        // Measurement `app-mitlesen` (kern/wirkung.py): that something was
        // written, never what.
        .onChange(of: note.written) { _, written in
            if written { Task { await model.reportUiEvent("app_transcript_saved") } }
        }
    }

    private func button(_ choice: String) -> some View {
        let chosen = note.document.outcome == choice
        let color = outcomeColor(choice)
        return Button {
            note.document.outcome = chosen ? nil : choice
        } label: {
            HStack(spacing: 8) {
                Circle().fill(color).frame(width: 9, height: 9)
                Text(OutcomeBadge.label(for: choice))
                    .font(RatsFont.body(14.5, weight: chosen ? .semibold : .medium))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 12)
            .frame(minHeight: 46)
            .background(chosen ? color.opacity(0.13) : RatsColor.stage,
                        in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous)
                .strokeBorder(chosen ? color : RatsColor.border, lineWidth: chosen ? 1.5 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

/// The own note to the item, to read; „Bearbeiten" puts the field in its
/// place. Nothing at all where there is no note.
private struct PreparedNote: View {
    @State var note: NoteDraft
    let dk: Data
    let keyVersion: Int
    let typing: (Bool) -> Void
    @State private var editing = false

    var body: some View {
        Group {
            if editing {
                VStack(alignment: .leading, spacing: 6) {
                    title
                    NoteEditor(note: note, dk: dk, keyVersion: keyVersion, typing: typing)
                }
            } else if !note.document.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    HStack(alignment: .firstTextBaseline) {
                        title
                        Spacer()
                        Button("Bearbeiten") { editing = true }
                            .font(RatsFont.body(13, weight: .medium))
                            .foregroundStyle(RatsColor.primary)
                    }
                    Text(note.text)
                        .font(RatsFont.body(15))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineSpacing(2)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(.leading, 12)
                .overlay(alignment: .leading) {
                    Capsule().fill(RatsColor.signal).frame(width: 3)
                }
            }
        }
    }

    private var title: some View {
        Text("Meine Notiz")
            .font(RatsFont.body(13, weight: .semibold))
            .foregroundStyle(RatsColor.secondary)
    }
}
