import PDFKit
import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The head of a sheet: number, kind, template. Stays at the top of the phone
/// while one reads the sheet, with the way back to the agenda.
struct FolderBand: View {
    let item: SessionFolder.Item
    let back: (() -> Void)?

    var body: some View {
        HStack(spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(item.itemNumber)
                    .font(RatsFont.title(22)).foregroundStyle(RatsColor.primary)
                    .fixedSize()
                Text([item.typeLabel, item.facts?.templateNumber.map { "Vorlage\u{00a0}\($0)" }].compactMap { $0 }.joined(separator: " · "))
                    .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    .lineLimit(1)
                if item.important { ItemTag(text: "Wichtig", color: RatsColor.primary, filled: true) }
            }
            Spacer(minLength: 0)
            if let back {
                Button(action: back) {
                    RatsIcon(.listOrdered, size: 17)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 44, height: 40)
                        .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Zur Tagesordnung")
            }
        }
        .padding(.top, back == nil ? 12 : 4)
        .padding(.bottom, back == nil ? 8 : 4)
        .frame(maxWidth: .infinity, alignment: .leading)
        // A little wider than the cards, so that their edges stay under it.
        .background(RatsColor.page.padding(.horizontal, -3))
        .accessibilityElement(children: .contain)
    }
}

/// One item: the title leads to its page, below it a row per question one has
/// before a meeting. Where there is room, the questions stand on the left.
struct FolderSheet: View {
    let model: AppModel
    let ksinr: Int
    let item: SessionFolder.Item
    let wide: Bool
    let noted: Bool
    let read: (FolderReading) -> Void
    let note: (Bool) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button { model.navigation.append(.agendaItem(ksinr: ksinr, item: item.itemNumber)) } label: { head }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityHint("Öffnet die Seite des Punkts")
            ForEach(Array(item.rows.enumerated()), id: \.offset) { _, row in
                FolderLine(label: row.label, accent: row.accent, wide: wide) {
                    FolderRowContent(model: model, content: row.content, documents: item.facts?.documents ?? [], read: read)
                }
            }
            if model.feature("notizen"), model.user != nil {
                FolderLine(label: "Meine Notiz", accent: false, wide: wide) {
                    FolderNote(model: model, targetKey: "\(ksinr)|\(item.itemNumber)", title: item.title, noted: noted, mark: note)
                }
            }
        }
        .background(RatsColor.card)
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
    }

    private var head: some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(alignment: .leading, spacing: 8) {
                Text(item.shortTitle)
                    .font(RatsFont.title(21)).foregroundStyle(RatsColor.text)
                    .accessibilityAddTraits(.isHeader)
                if let applicant = item.facts?.applicant {
                    HStack(alignment: .firstTextBaseline, spacing: 7) {
                        Circle().fill(partyChipColor(applicant)).frame(width: 8, height: 8).offset(y: -1)
                        Text(applicant).font(RatsFont.body(14, weight: .medium)).foregroundStyle(RatsColor.secondary)
                    }
                } else if let office = item.facts?.office {
                    Text(office).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                }
                if let summary = item.summary {
                    Text(summary).font(RatsFont.body(16)).foregroundStyle(RatsColor.bodyText).lineSpacing(2.5)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            .multilineTextAlignment(.leading)
            Spacer(minLength: 0)
            RatsIcon(.chevronRight, size: 14).foregroundStyle(RatsColor.muted).padding(.top, 7)
        }
        .padding(18)
        .contentShape(Rectangle())
    }
}

/// Label and content: beside each other or, on the phone, below.
private struct FolderLine<Content: View>: View {
    let label: String
    let accent: Bool
    let wide: Bool
    @ViewBuilder let content: Content
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let beside = wide && !typeSize.isAccessibilitySize
        VStack(spacing: 0) {
            Rectangle().fill(RatsColor.separator).frame(height: 1)
            let layout = beside
                ? AnyLayout(HStackLayout(alignment: .firstTextBaseline, spacing: 20))
                : AnyLayout(VStackLayout(alignment: .leading, spacing: 5))
            layout {
                Text(label)
                    .font(RatsFont.body(14, weight: .semibold))
                    .foregroundStyle(accent ? RatsColor.signalInk : RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(width: beside ? 150 : nil, alignment: .leading)
                    .accessibilityAddTraits(.isHeader)
                content.frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 13)
        }
    }
}

// MARK: - Rows

private struct FolderRowContent: View {
    let model: AppModel
    let content: FolderRow.Content
    let documents: [SessionFolder.Document]
    let read: (FolderReading) -> Void

    var body: some View {
        switch content {
        case let .text(text):
            Text(text)
                .font(RatsFont.body(15.5)).foregroundStyle(RatsColor.bodyText).lineSpacing(2)
                .fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
        case let .statements(groups):
            VStack(alignment: .leading, spacing: 12) {
                ForEach(Array(groups.enumerated()), id: \.offset) { _, group in
                    VStack(alignment: .leading, spacing: 7) {
                        if let label = group.label {
                            Text(label).font(RatsFont.body(13, weight: .medium)).foregroundStyle(RatsColor.muted)
                        }
                        ForEach(Array(group.statements.enumerated()), id: \.offset) { _, statement in
                            sourced(statement.listNo, page: statement.page, url: statement.url) { sentence(statement) }
                        }
                    }
                }
            }
        case let .motions(motions):
            VStack(alignment: .leading, spacing: 12) {
                ForEach(motions, id: \.listNo) { motion in
                    sourced(motion.listNo, page: nil, url: motion.url) { self.motion(motion) }
                }
            }
        case let .nextStops(stops):
            VStack(alignment: .leading, spacing: 5) {
                ForEach(stops, id: \.self) { stop in
                    Text("\(RatsDate.short(stop.sessionDate) ?? stop.sessionDate) · \(stop.committee)")
                        .font(RatsFont.body(15.5)).foregroundStyle(RatsColor.bodyText)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        case let .history(stations):
            VStack(alignment: .leading, spacing: 12) {
                ForEach(Array(stations.enumerated()), id: \.offset) { _, station in self.station(station) }
            }
        case let .documents(documents):
            VStack(alignment: .leading, spacing: 0) {
                ForEach(documents, id: \.listNo) { document in self.document(document) }
            }
        }
    }

    private func sentence(_ statement: SessionFolder.Statement) -> some View {
        // The sentence may say „ab diesem Datum" — the date stands before it.
        let date = RatsDate.short(statement.date).map { Text("\($0): ").bold() } ?? Text("")
        return (date + Text(statement.text))
            .font(RatsFont.body(15.5)).foregroundStyle(RatsColor.bodyText).lineSpacing(2)
    }

    private func motion(_ motion: SessionFolder.Amendment) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            if !motion.applicants.isEmpty || motion.outcome != nil {
                HStack(alignment: .firstTextBaseline, spacing: 7) {
                    if let first = motion.applicants.first {
                        Circle().fill(partyChipColor(first)).frame(width: 8, height: 8).offset(y: -1)
                    }
                    Text(motion.applicants.joined(separator: ", "))
                        .font(RatsFont.body(15, weight: .semibold)).foregroundStyle(RatsColor.text)
                    if let outcome = motion.outcome { OutcomeBadge(outcome).fixedSize() }
                }
            }
            Text(motion.text ?? motion.title)
                .font(RatsFont.body(15.5)).foregroundStyle(RatsColor.bodyText).lineSpacing(2)
            if let reason = motion.reason {
                Text(reason).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            }
        }
    }

    private func station(_ station: SessionFolder.Station) -> some View {
        Button { model.navigation.append(.agendaItem(ksinr: station.ksinr, item: station.itemNumber)) } label: {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("\(RatsDate.short(station.sessionDate) ?? station.sessionDate) · \(Committee.short(station.committee))")
                        .font(RatsFont.body(15.5, weight: .medium)).foregroundStyle(RatsColor.text)
                    if let outcome = station.outcome {
                        HStack(spacing: 8) {
                            OutcomeBadge(outcome).fixedSize()
                            if let vote = station.vote {
                                Text(voteLabel(vote)).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                            }
                        }
                    }
                    if let text = station.text {
                        Text(text).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                    }
                }
                .multilineTextAlignment(.leading)
                .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                RatsIcon(.chevronRight, size: 12).foregroundStyle(RatsColor.muted)
            }
            .contentShape(Rectangle())
            .accessibilityElement(children: .combine)
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityHint("Öffnet den Punkt von damals")
    }

    private func document(_ document: SessionFolder.Document) -> some View {
        Button { read(FolderReading(title: document.title, address: document.url, page: nil)) } label: {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text("\(document.listNo)")
                    .font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted)
                    .frame(minWidth: 16, alignment: .leading)
                Text(document.title)
                    .font(RatsFont.body(15)).foregroundStyle(RatsColor.primary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                if let pages = document.pages {
                    Text(pages == 1 ? "1 Seite" : "\(pages) Seiten")
                        .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary).fixedSize()
                }
            }
            .padding(.vertical, 7)
            .contentShape(Rectangle())
            .accessibilityElement(children: .combine)
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityHint("Öffnet das Dokument")
    }

    /// A sentence with the place it comes from: number in the list of
    /// documents and page. A tap opens exactly that page.
    @ViewBuilder
    private func sourced(_ number: Int?, page: Int?, url: String?, @ViewBuilder _ text: () -> some View) -> some View {
        let row = HStack(alignment: .firstTextBaseline, spacing: 10) {
            text().multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if let number {
                Text(page.map { "\(number), S. \($0)" } ?? "\(number)")
                    .font(RatsFont.mono(10.5)).foregroundStyle(RatsColor.muted)
                    .padding(.horizontal, 5).padding(.vertical, 1.5)
                    .background(RatsColor.border.opacity(0.5), in: RoundedRectangle(cornerRadius: 4))
                    .fixedSize()
                    .accessibilityLabel("Unterlage \(number)\(page.map { ", Seite \($0)" } ?? "")")
            }
        }
        if let url {
            Button {
                let title = documents.first { $0.listNo == number }?.title ?? "Unterlage"
                read(FolderReading(title: title, address: url, page: page))
            } label: { row.contentShape(Rectangle()).accessibilityElement(children: .combine) }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityHint("Öffnet die Stelle im Dokument")
        } else {
            row
        }
    }
}

// MARK: - The own note

/// The own note in the sheet: to read when the notes are open, else one line
/// that opens them. Thirty lock cards one under the other would bury the folder.
private struct FolderNote: View {
    let model: AppModel
    let targetKey: String
    let title: String?
    let noted: Bool
    /// Tells the agenda when a note begins or goes.
    let mark: (Bool) -> Void
    @State private var editing = false

    private var draft: NoteDraft { model.noteDraft(targetKind: "agenda_item", targetKey: targetKey, title: title) }

    var body: some View {
        Group {
            if editing {
                NotesLockGate(model: model, wofuer: "Punkt") { dk, keyVersion in
                    NoteEditor(note: draft, dk: dk, keyVersion: keyVersion)
                        .id("\(targetKey)|\(keyVersion)")
                }
            } else if model.notesKey != nil, !draft.document.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Text(draft.text)
                        .font(RatsFont.body(15.5)).foregroundStyle(RatsColor.bodyText).lineSpacing(2)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                    action("Bearbeiten", nil)
                }
            } else {
                action(noted ? "Notiz öffnen" : "Notiz schreiben", noted ? .lock : .squarePen)
            }
        }
        .task(id: "\(model.notesKeyVersion ?? 0)|\(model.notesKey == nil)|\(noted)") {
            guard noted, let dk = model.notesKey, let version = model.notesKeyVersion else { return }
            await draft.oeffnen(dk: dk, keyVersion: version)
        }
        .onChange(of: draft.document.isEmpty) { _, empty in
            // Closing empties the text on the screen too; the note is still there.
            if model.notesKey != nil, draft.geladen { mark(!empty) }
        }
    }

    private func action(_ title: String, _ glyph: RatsGlyph?) -> some View {
        Button { editing = true } label: {
            HStack(spacing: 7) {
                if let glyph { RatsIcon(glyph, size: 14) }
                Text(title).font(RatsFont.body(14.5, weight: .medium))
            }
            .foregroundStyle(RatsColor.primary)
            .frame(minHeight: 30)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
    }
}

// MARK: - A document

struct FolderReading: Identifiable {
    let title: String
    let address: String
    let page: Int?
    var id: String { "\(address)|\(page ?? 0)" }
}

/// A document of the council information system, opened at the page a sentence
/// comes from.
struct FolderDocumentSheet: View {
    let reading: FolderReading
    @Environment(\.dismiss) private var dismiss
    @State private var document: PDFDocument?
    @State private var failed = false

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader(reading.title, trailingTitle: "Fertig", trailingAction: { dismiss() })
            if let document {
                FolderPDF(document: document, page: reading.page ?? 1).ignoresSafeArea(edges: .bottom)
            } else {
                Group {
                    if failed {
                        VStack(spacing: 14) {
                            RatsEmptyState(title: "Dokument nicht verfügbar",
                                           message: "Es ließ sich hier nicht öffnen.", symbol: .fileClock)
                            if let url = URL(string: reading.address) {
                                Link(destination: url) {
                                    RatsLabel("Im Browser öffnen", .arrowUpRight).frame(maxWidth: .infinity)
                                }
                                .buttonStyle(SecondaryButtonStyle())
                            }
                        }
                    } else {
                        RatsLoadingState(message: "Dokument wird geladen …")
                    }
                }
                .frame(maxWidth: 520)
                .padding(18)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            }
        }
        .background(RatsColor.page)
        .task { await load() }
    }

    private func load() async {
        // The page is for the reader, not for the server.
        guard let url = URL(string: reading.address.components(separatedBy: "#")[0]),
              let (data, _) = try? await URLSession.shared.data(from: url),
              let loaded = PDFDocument(data: data) else {
            if !Task.isCancelled { failed = true }
            return
        }
        document = loaded
    }
}

private struct FolderPDF: UIViewRepresentable {
    let document: PDFDocument
    let page: Int

    func makeUIView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.document = document
        return view
    }

    func updateUIView(_ view: PDFView, context: Context) {
        guard context.coordinator.page != page, let target = document.page(at: max(0, page - 1)) else { return }
        context.coordinator.page = page
        // The view has no size yet; without waiting it stays on page one.
        Task { @MainActor in
            try? await Task.sleep(for: .milliseconds(120))
            view.go(to: PDFDestination(page: target, at: CGPoint(x: 0, y: target.bounds(for: .cropBox).maxY)))
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }
    final class Coordinator { var page: Int? }
}
