import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The session folder (`/werkzeuge/mappe`, flag `sitzungsmappe`, permission
/// `council_tools`): without a session the choice, with one the folder.
struct SessionFolderRouteView: View {
    let model: AppModel
    let ksinr: Int?

    var body: some View {
        if !model.featuresLoaded {
            RatsLoadingState(message: "Mappe wird geladen …").padding(18)
        } else if !model.hasSessionFolder {
            RatsEmptyState(title: "Für Ratsmitglieder",
                           message: "Die Sitzungsmappe gehört zu den Werkzeugen für die Ratsarbeit.",
                           symbol: .folderOpen)
                .padding(18)
                .frame(maxWidth: 760, maxHeight: .infinity, alignment: .top)
        } else if let ksinr {
            SessionFolderView(model: model, ksinr: ksinr)
        } else {
            SessionFolderChoiceView(model: model)
        }
    }
}

extension AppModel {
    var hasSessionFolder: Bool { feature("sitzungsmappe") && (user?.can("council_tools") ?? false) }
}

// MARK: - Which session?

struct SessionFolderChoiceView: View {
    let model: AppModel
    @State private var folders: SessionFolders?
    @State private var error: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                NotesBoard(kicker: "Für die Ratsarbeit", title: "Sitzungsmappe", lotti: .explain) {
                    Text("Eine Sitzung als ein Dokument zum Vorbereiten, hier oder als PDF.")
                        .font(RatsFont.body(14.5))
                        .foregroundStyle(RatsColor.bodyText)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if let folders {
                    list(folders)
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                } else {
                    RatsLoadingState(message: "Sitzungen werden geladen …")
                }
            }
            .frame(maxWidth: 980, alignment: .leading)
            .padding(18)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.page)
        .refreshable { await load() }
        // Opened by a link at a cold start, the account arrives later.
        .task(id: model.user?.id) { if folders == nil { await load() } }
        .lottiPageTitle("Sitzungsmappe", for: .sessionFolder(ksinr: nil), model: model)
    }

    @ViewBuilder
    private func list(_ folders: SessionFolders) -> some View {
        let coming = !folders.upcoming.isEmpty
        let sessions = coming ? folders.upcoming : folders.recent
        let own = sessions.filter(\.own), others = sessions.filter { !$0.own }
        if !coming {
            Text("Kommende Sitzungen stehen hier, sobald ihre Tagesordnung im Ratsinfo ist.")
                .font(RatsFont.body(14.5))
                .foregroundStyle(RatsColor.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        if !own.isEmpty { group("Deine Gremien", own) }
        if !others.isEmpty {
            group(own.isEmpty ? (coming ? "Nächste Sitzungen" : "Letzte Sitzungen") : "Weitere Sitzungen", others)
        }
    }

    private func group(_ title: String, _ sessions: [SessionFolderChoice]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker(title)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 320), spacing: 12, alignment: .top)], spacing: 12) {
                ForEach(sessions) { session in row(session) }
            }
        }
    }

    private func row(_ session: SessionFolderChoice) -> some View {
        Button { model.navigation.append(.sessionFolder(ksinr: session.ksinr)) } label: {
            HStack(spacing: 14) {
                if let asset = CommitteeCopy.imageAssetName(session.committee) {
                    Image(asset).resizable().scaledToFill().scaleEffect(1.1)
                        .frame(width: 60, height: 60)
                        .clipShape(RoundedRectangle(cornerRadius: 13, style: .continuous))
                        .accessibilityHidden(true)
                } else {
                    RatsIcon(Committee.glyph(session.committee), size: 22)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 60, height: 60)
                        .background(RatsColor.primary.opacity(0.1), in: RoundedRectangle(cornerRadius: 13, style: .continuous))
                }
                VStack(alignment: .leading, spacing: 3) {
                    Text(Committee.short(session.committee))
                        .font(RatsFont.body(16.5, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                        .fixedSize(horizontal: false, vertical: true)
                    Text([RatsDate.weekday(session.sessionDate), session.sessionTime.map { "\($0.prefix(5)) Uhr" }]
                        .compactMap { $0 }.joined(separator: " · "))
                        .font(RatsFont.body(14))
                        .foregroundStyle(RatsColor.secondary)
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
                RatsIcon(.chevronRight, size: 14).foregroundStyle(RatsColor.muted)
            }
            .padding(12)
            .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
            .contentShape(Rectangle())
            .accessibilityElement(children: .combine)
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityHint("Öffnet die Mappe")
    }

    private func load() async {
        do {
            folders = try await model.api.get("/api/tools/session-folders")
            error = nil
        } catch is CancellationError {
        } catch {
            if folders == nil { self.error = error.localizedDescription }
        }
    }
}

// MARK: - The folder

/// One session to prepare from: the agenda, then a sheet per item. On the
/// phone one long page with the agenda on top; where there is room, the agenda
/// stays on the left and says where one is.
struct SessionFolderView: View {
    let model: AppModel
    let ksinr: Int

    @State private var folder: SessionFolder?
    @State private var error: String?
    @State private var missing = false
    /// The sheet one is reading (iPad: marked on the left).
    @State private var current: String?
    /// Items with a note of one's own. Which ones the server knows, not what
    /// they say — so the mark needs no key.
    @State private var noted: Set<String> = []
    @State private var reading: FolderReading?

    private static let top = "top"

    var body: some View {
        GeometryReader { geometry in
            Group {
                if let folder {
                    if geometry.size.width >= SessionDetailView.splitWidth {
                        split(folder, width: geometry.size.width)
                    } else {
                        single(folder)
                    }
                } else {
                    ScrollView {
                        Group {
                            if missing {
                                RatsEmptyState(title: "Hier gibt es noch keine Mappe",
                                               message: "Zu dieser Sitzung steht noch keine Tagesordnung im Ratsinfo.",
                                               symbol: .folderOpen)
                            } else if let error {
                                ErrorCard(message: error) { Task { await load() } }
                            } else {
                                RatsLoadingState(message: "Mappe wird zusammengestellt …")
                            }
                        }
                        .frame(maxWidth: 760)
                        .padding(18)
                        .frame(maxWidth: .infinity)
                    }
                }
            }
        }
        .background(RatsColor.page)
        .task(id: model.user?.id) { if folder == nil { await load() } }
        .task(id: model.user?.id) { await loadNoted() }
        .sheet(item: $reading) { FolderDocumentSheet(reading: $0).ratsLargeSheet() }
        .lottiPageTitle(folder.map { "Mappe: \(Committee.short($0.committee)), \(RatsDate.weekday($0.sessionDate) ?? $0.sessionDate)" },
                        for: .sessionFolder(ksinr: ksinr), model: model)
    }

    private func load() async {
        do {
            folder = try await model.api.get("/api/tools/session-folders/\(ksinr)")
            error = nil
        } catch is CancellationError {
        } catch {
            guard folder == nil else { return }
            missing = (error as? APIError)?.statusCode == 404
            self.error = error.localizedDescription
        }
    }

    private func loadNoted() async {
        guard model.feature("notizen"), let owner = model.user?.id else { return }
        model.restoreNotesKey(owner: owner)
        guard let list: NoteList = try? await model.api.get(
                "/api/notes", query: [URLQueryItem(name: "target_kind", value: "agenda_item")]) else { return }
        let prefix = "\(ksinr)|"
        noted = Set(list.notes.filter { $0.kind == NoteDraft.note && $0.targetKey.hasPrefix(prefix) }
            .map { String($0.targetKey.dropFirst(prefix.count)) })
    }

    /// Written or emptied here just now.
    private func mark(_ number: String, _ written: Bool) {
        if written { noted.insert(number) } else { noted.remove(number) }
    }

    // MARK: Layout

    private func single(_ folder: SessionFolder) -> some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0, pinnedViews: [.sectionHeaders]) {
                    FolderHead(model: model, folder: folder, noted: noted)
                        .padding(.bottom, 20)
                        .id(Self.top)
                    FolderAgenda(folder: folder, noted: noted) { jump(to: $0, proxy) }
                    sheets(folder, wide: false) { jump(to: Self.top, proxy) }
                }
                .frame(maxWidth: 760, alignment: .leading)
                .padding(18)
                .frame(maxWidth: .infinity)
            }
        }
    }

    private func split(_ folder: SessionFolder, width: CGFloat) -> some View {
        ScrollViewReader { proxy in
            HStack(spacing: 0) {
                FolderSideAgenda(folder: folder, noted: noted, current: current) { jump(to: $0 ?? Self.top, proxy) }
                    .frame(width: min(360, max(290, width * 0.3)))
                Divider().overlay(RatsColor.border)
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 0) {
                        FolderHead(model: model, folder: folder, noted: noted)
                            .padding(.bottom, 8)
                            .onGeometryChange(for: Bool.self) { $0.frame(in: .scrollView(axis: .vertical)).maxY > 160 } action: {
                                if $0 { current = nil }
                            }
                            // Outermost: the lazy list finds a row it has
                            // not built only by the id on its surface.
                            .id(Self.top)
                        sheets(folder, wide: true, back: nil)
                    }
                    .frame(maxWidth: 860, alignment: .leading)
                    .padding(22)
                    .frame(maxWidth: .infinity)
                }
            }
        }
    }

    @ViewBuilder
    private func sheets(_ folder: SessionFolder, wide: Bool, back: (() -> Void)?) -> some View {
        ForEach(folder.sheets) { item in
            Section {
                FolderSheet(model: model, ksinr: ksinr, item: item, wide: wide, noted: noted.contains(item.itemNumber),
                            read: { reading = $0 }, note: { mark(item.itemNumber, $0) })
                .padding(.bottom, 14)
                .onGeometryChange(for: Bool.self) {
                    let frame = $0.frame(in: .scrollView(axis: .vertical))
                    return frame.minY < 160 && frame.maxY > 160
                } action: { if $0 { current = item.itemNumber } }
            } header: {
                FolderBand(item: item, back: back).id(item.itemNumber)
            }
        }
    }

    /// Twice: the rows between are not built yet, and the list only knows how
    /// high they are once they are.
    private func jump(to id: String, _ proxy: ScrollViewProxy) {
        // A field one is writing in would hold the list where it is.
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
        withAnimation(RatsMotion.travel) { proxy.scrollTo(id, anchor: .top) }
        Task {
            try? await Task.sleep(for: .milliseconds(380))
            proxy.scrollTo(id, anchor: .top)
        }
    }
}

// MARK: - Head

private struct FolderHead: View {
    let model: AppModel
    let folder: SessionFolder
    let noted: Set<String>
    @State private var printing = false
    @State private var failed = false
    @State private var anchor = ShareAnchor()

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .leading, spacing: 6) {
                Text(["Sitzungsmappe", RatsDate.weekday(folder.sessionDate), folder.sessionTime.map { "\($0.prefix(5)) Uhr" }]
                    .compactMap { $0 }.joined(separator: " · ").uppercased())
                    .font(RatsFont.mono(11.5)).tracking(0.5)
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
                Text(Committee.short(folder.committee))
                    .font(RatsFont.title(32))
                    .foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityLabel(folder.committee)
                    .accessibilityAddTraits(.isHeader)
                if let location = folder.location {
                    Text(location).font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if let summary = folder.summary {
                Text(summary)
                    .font(RatsFont.body(16)).foregroundStyle(RatsColor.bodyText).lineSpacing(2.5)
                    .fixedSize(horizontal: false, vertical: true)
            }
            RatsLabel("Automatisch aus den Unterlagen zusammengestellt", .sparkles, size: 12)
                .font(RatsFont.body(12.5)).foregroundStyle(RatsColor.muted)
            HStack(spacing: 10) {
                Menu {
                    Button("Mit Platz für Notizen") { share(.lines) }
                    if ownNotesWithinReach { Button("Mit meinen Notizen", action: shareWithOwnNotes) }
                    Button("Nur die Mappe") { share(.plain) }
                } label: {
                    RatsLabel(printing ? "Wird erstellt …" : "Als PDF", .fileDown).frame(maxWidth: .infinity)
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(printing)
                .background(ShareAnchorView(anchor: anchor))
                .accessibilityHint("Zum Drucken, Sichern oder Weitergeben")
                Button { model.navigation.append(.sessions(ksinr: folder.ksinr, tops: [])) } label: {
                    Text("Zur Sitzung").frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
            }
            .frame(maxWidth: 480)
            if failed {
                Text("Das PDF ließ sich nicht erstellen.")
                    .font(RatsFont.body(13.5)).foregroundStyle(RatsColor.danger)
            }
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.board)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(RatsColor.boardBorder))
        // The own notes for paper — read with the open key, gone with the lock.
        .task(id: [model.notesKeyVersion ?? 0, noted.count, model.notesKey == nil ? 0 : 1]) { await openNotes() }
    }

    /// Open, or one look at the phone away.
    private var ownNotesWithinReach: Bool {
        !noted.isEmpty && (model.notesKey == nil ? model.notesOnDevice : !ownNotes.isEmpty)
    }

    private var ownNotes: [String: String] {
        guard model.notesKey != nil else { return [:] }
        return noted.reduce(into: [:]) { texts, number in
            let text = draft(number).text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !text.isEmpty { texts[number] = text }
        }
    }

    private func draft(_ number: String) -> NoteDraft {
        model.noteDraft(targetKind: "agenda_item", targetKey: "\(folder.ksinr)|\(number)",
                        title: folder.items.first { $0.itemNumber == number }?.title)
    }

    private func openNotes() async {
        guard let dk = model.notesKey, let version = model.notesKeyVersion else { return }
        for number in noted { await draft(number).oeffnen(dk: dk, keyVersion: version) }
    }

    private func shareWithOwnNotes() {
        Task {
            if model.notesKey == nil {
                guard await model.unlockNotesOnDevice() else { return }
                await openNotes()
            }
            share(.own(ownNotes))
        }
    }

    private func share(_ style: FolderPaper.Style) {
        printing = true
        failed = false
        Task {
            defer { printing = false }
            do {
                let file = try await FolderPaper.write(folder, style: style)
                anchor.share(file) { FolderPaper.clear() }
            } catch {
                failed = true
            }
        }
    }
}

// MARK: - The agenda

/// „Ö 1–3": the number of a line, one item or the formalities side by side.
private func lineNumber(_ line: [SessionFolder.Item]) -> String {
    guard let first = line.first, let last = line.last, line.count > 1 else { return line.first?.itemNumber ?? "" }
    return first.itemNumber + "–" + last.itemNumber.drop { !$0.isNumber }
}

private func closedText(_ count: Int) -> String {
    "Dazu \(count == 1 ? "ein Punkt" : "\(count) Punkte") in nichtöffentlicher Sitzung."
}

/// Every public item in one line; what carries a sheet leads there.
private struct FolderAgenda: View {
    let folder: SessionFolder
    let noted: Set<String>
    let open: (String) -> Void

    var body: some View {
        let lines = folder.agendaLines
        VStack(alignment: .leading, spacing: 10) {
            Text("Tagesordnung")
                .font(RatsFont.title(24)).foregroundStyle(RatsColor.text)
                .accessibilityAddTraits(.isHeader)
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(lines.enumerated()), id: \.offset) { index, line in
                    let stage = line.first?.stage
                    if let stage, stage != (index > 0 ? lines[index - 1].first?.stage : nil) {
                        MonoKicker(stage).padding(.top, index == 0 ? 14 : 18).padding(.bottom, 2)
                    } else if index > 0 {
                        Divider().overlay(RatsColor.separator)
                    }
                    if let item = line.first, item.facts != nil {
                        Button { open(item.itemNumber) } label: { row(item) }
                            .buttonStyle(RatsPlainButtonStyle())
                            .accessibilityHint("Zum Blatt des Punkts")
                    } else {
                        formalities(line)
                    }
                }
                if folder.closedCount > 0 {
                    Divider().overlay(RatsColor.separator)
                    Text(closedText(folder.closedCount))
                        .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                        .padding(.vertical, 12)
                }
            }
            .padding(.horizontal, 16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        }
        .padding(.bottom, 16)
    }

    private func number(_ text: String) -> some View {
        Text(text).font(RatsFont.mono(12)).foregroundStyle(RatsColor.muted)
            .fixedSize().frame(minWidth: 54, alignment: .leading)
    }

    private func row(_ item: SessionFolder.Item) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            number(item.itemNumber)
            VStack(alignment: .leading, spacing: 3) {
                Text(item.shortTitle)
                    .font(RatsFont.body(15.5, weight: .semibold)).foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                FolderMarks(item: item, noted: noted.contains(item.itemNumber))
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 0)
        }
        .padding(.vertical, 11)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    private func formalities(_ line: [SessionFolder.Item]) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            number(lineNumber(line))
            Text(line.map(\.shortTitle).joined(separator: " · "))
                .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                .lineLimit(3)
        }
        .padding(.vertical, 11)
        .accessibilityElement(children: .combine)
    }
}

/// Under a title of the agenda: kind and cost, and what is special about it.
private struct FolderMarks: View {
    let item: SessionFolder.Item
    let noted: Bool

    var body: some View {
        let words = [item.typeLabel, item.costLabel].compactMap { $0 }.joined(separator: " · ")
        if !words.isEmpty || item.important || noted {
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                if item.important { ItemTag(text: "Wichtig", color: RatsColor.primary, filled: true) }
                if !words.isEmpty {
                    Text(words).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary).lineLimit(1)
                }
                if noted {
                    RatsIcon(.squarePen, size: 12).foregroundStyle(RatsColor.signalInk)
                        .accessibilityLabel("Mit deiner Notiz")
                }
            }
        }
    }
}

/// The agenda beside the sheets on the iPad.
private struct FolderSideAgenda: View {
    let folder: SessionFolder
    let noted: Set<String>
    let current: String?
    let open: (String?) -> Void

    var body: some View {
        let lines = folder.agendaLines
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 2) {
                    Button { open(nil) } label: {
                        HStack(spacing: 10) {
                            RatsIcon(.folderOpen, size: 15)
                                .foregroundStyle(current == nil ? RatsColor.primaryText : RatsColor.primary)
                                .frame(width: 32, height: 32)
                                .background(current == nil ? RatsColor.primary : RatsColor.primary.opacity(0.1),
                                            in: RoundedRectangle(cornerRadius: 9, style: .continuous))
                            Text("Überblick").font(RatsFont.body(15, weight: .semibold)).foregroundStyle(RatsColor.text)
                            Spacer(minLength: 0)
                        }
                        .padding(10)
                        .background(current == nil ? RatsColor.primary.opacity(0.1) : .clear,
                                    in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .id("overview")
                    ForEach(Array(lines.enumerated()), id: \.offset) { index, line in
                        if let stage = line.first?.stage, stage != (index > 0 ? lines[index - 1].first?.stage : nil) {
                            MonoKicker(stage).padding(.horizontal, 10).padding(.top, 14).padding(.bottom, 4)
                        }
                        if let item = line.first, item.facts != nil {
                            row(item)
                        } else {
                            HStack(alignment: .firstTextBaseline, spacing: 8) {
                                number(lineNumber(line), on: false)
                                Text(line.map(\.shortTitle).joined(separator: " · "))
                                    .font(RatsFont.body(12.5)).foregroundStyle(RatsColor.secondary)
                                    .lineLimit(3)
                            }
                            .padding(.horizontal, 10).padding(.vertical, 6)
                            .accessibilityElement(children: .combine)
                        }
                    }
                    if folder.closedCount > 0 {
                        Text(closedText(folder.closedCount))
                            .font(RatsFont.body(12.5)).foregroundStyle(RatsColor.secondary)
                            .padding(10)
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 12)
            }
            .onChange(of: current) { _, number in
                withAnimation(RatsMotion.travel) { proxy.scrollTo(number.map { "side \($0)" } ?? "overview") }
            }
        }
        .background(RatsColor.page)
    }

    private func number(_ text: String, on: Bool) -> some View {
        Text(text).font(RatsFont.mono(11.5, weight: on ? .semibold : .medium))
            .foregroundStyle(on ? RatsColor.primary : RatsColor.muted)
            .fixedSize().frame(minWidth: 48, alignment: .leading)
    }

    private func row(_ item: SessionFolder.Item) -> some View {
        let on = current == item.itemNumber
        return Button { open(item.itemNumber) } label: {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                number(item.itemNumber, on: on)
                VStack(alignment: .leading, spacing: 3) {
                    Text(item.shortTitle)
                        .font(RatsFont.body(14, weight: on ? .semibold : .medium)).foregroundStyle(RatsColor.text)
                        .lineLimit(3)
                    if item.important || noted.contains(item.itemNumber) {
                        HStack(spacing: 7) {
                            if item.important { ItemTag(text: "Wichtig", color: RatsColor.primary, filled: true) }
                            if noted.contains(item.itemNumber) {
                                RatsIcon(.squarePen, size: 12).foregroundStyle(RatsColor.signalInk)
                                    .accessibilityLabel("Mit deiner Notiz")
                            }
                        }
                    }
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 10).padding(.vertical, 8)
            .background(on ? RatsColor.primary.opacity(0.1) : .clear, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
            .accessibilityElement(children: .combine)
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityAddTraits(on ? .isSelected : [])
        .id("side \(item.itemNumber)")
    }
}
