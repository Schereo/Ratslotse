import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Meine Notizen" (Mehr → Für dich, Schalter `notizen`): alle eigenen
/// Notizen auf einen Blick, wie sie geschützt sind, und der Export.
///
/// Bis 12/2026 gab es keine Übersicht — Notizen standen nur an ihrem Punkt
/// oder Beschluss, und unter „Notizen" in den Einstellungen lagen Passkeys,
/// Notfall-Code und Passphrase. Tim, 04.12.2026: „Dort sollten wir doch
/// vielleicht eher die Notizen anzeigen und wie die Notizen verschlüsselt
/// sind." Der Zugang steht seitdem allein in den Einstellungen
/// (`NotesManagementView`).
///
/// Die Vorschau entschlüsselt die App selbst; der Server liefert nur, wozu
/// eine Notiz gehört (öffentliche Ratsdaten). Ist sie zu, stehen dort, wo
/// sonst der Text steht, graue Balken.
struct NotesOverviewView: View {
    let model: AppModel

    @State private var notes: [NoteEntry]?
    @State private var shared: [SharedNotesListing.Note] = []
    @State private var previews: [String: String] = [:]
    @State private var error: String?
    @State private var export: URL?
    @State private var exporting = false
    @State private var showsAccess = false

    var body: some View {
        ScrollViewReader { proxy in
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                board
                if let notes {
                    if notes.isEmpty && shared.isEmpty {
                        RatsEmptyState(title: "Noch keine Notizen",
                                       message: "Notizen schreibst du an jedem Punkt und Beschluss, unter „Meine Notiz“.",
                                       symbol: .squarePen)
                    } else {
                        if !notes.isEmpty { privateSection(notes) }
                        if !shared.isEmpty { sharedSection }
                    }
                    protection.id("schutz")
                    if !notes.isEmpty { exportButton }
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                } else {
                    RatsLoadingState(message: "Notizen werden geladen")
                }
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 16)
            .frame(maxWidth: 760)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.page)
#if DEBUG
        // Visual QA: `RATSLOTSE_DEBUG_NOTES_SECTION=schutz` rollt nach unten.
        .onChange(of: notes != nil) { _, loaded in
            if loaded, let section = ratsDebugValue("RATSLOTSE_DEBUG_NOTES_SECTION") {
                Task { try? await Task.sleep(for: .milliseconds(300)); proxy.scrollTo(section, anchor: .bottom) }
            }
        }
#endif
        }
        .lottiPageTitle("Meine Notizen", for: .notes, model: model)
        .task { await load() }
        .task(id: model.notesKey) {
            if model.notesKey == nil { exportWeg() }
            // Opened with a newer key than this list knows: load it again.
            if let v = model.notesKeyVersion, notes?.contains(where: { $0.keyVersion < v }) == true {
                await load()
            } else {
                await entschluesseln()
            }
        }
        .sheet(isPresented: $showsAccess) {
            NotesManagementView(model: model).ratsLargeSheet()
        }
    }

    // MARK: Head

    private var board: some View {
        NotesBoard(kicker: "Nur für dich", title: "Meine Notizen", lotti: nil) {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 7) {
                    Circle()
                        .fill(model.notesKey == nil ? RatsColor.muted : RatsColor.success)
                        .frame(width: 8, height: 8)
                    Text(model.notesKey == nil ? "Zu" : "Offen")
                        .font(RatsFont.body(13, weight: .semibold))
                        .foregroundStyle(RatsColor.bodyText)
                }
                .padding(.horizontal, 11)
                .padding(.vertical, 6)
                .background(Capsule().fill(RatsColor.card))
                .overlay(Capsule().stroke(RatsColor.boardBorder))
                if model.notesKey == nil, notes?.isEmpty == false {
                    NotesLockGate(model: model) { _, _ in EmptyView() }
                }
            }
        } trailing: {
            if let notes {
                VStack(alignment: .trailing, spacing: 0) {
                    Text("\(notes.count + shared.count)")
                        .font(RatsFont.title(44))
                        .foregroundStyle(RatsColor.primary)
                        .monospacedDigit()
                    Text(notes.count + shared.count == 1 ? "Notiz" : "Notizen")
                        .font(RatsFont.mono(10, weight: .semibold))
                        .foregroundStyle(RatsColor.secondary)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }

    // MARK: Lists

    private func privateSection(_ notes: [NoteEntry]) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            MonoKicker("Deine Notizen", trailing: "\(notes.count)")
            VStack(spacing: 0) {
                ForEach(Array(notes.enumerated()), id: \.offset) { index, note in
                    if index > 0 { Rectangle().fill(RatsColor.separator).frame(height: 1).padding(.leading, 50) }
                    Button { open(note) } label: {
                        row(glyph: glyph(note.targetKind), title: note.target?.title ?? fallback(note.targetKind),
                            meta: meta(note.target, kind: note.targetKind, updatedAt: note.updatedAt,
                                       transcript: note.kind == "transcript")) {
                            preview(for: note)
                        }
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                }
            }
            .padding(.horizontal, 14)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
        }
    }

    private var sharedSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            MonoKicker("Gemeinsam", trailing: "\(shared.count)")
            VStack(spacing: 0) {
                ForEach(Array(shared.enumerated()), id: \.element.id) { index, note in
                    if index > 0 { Rectangle().fill(RatsColor.separator).frame(height: 1).padding(.leading, 50) }
                    Button {
                        model.pendingSharedNote = PendingSharedNote(targetKind: note.targetKind,
                                                                    targetKey: note.targetKey, noteID: note.id)
                        open(kind: note.targetKind, key: note.targetKey)
                    } label: {
                        row(glyph: .usersRound, title: note.target?.title ?? fallback(note.targetKind),
                            meta: meta(note.target, kind: note.targetKind, updatedAt: note.updatedAt, transcript: false)) {
                            Text(mitWem(note))
                                .font(RatsFont.body(13))
                                .foregroundStyle(RatsColor.secondary)
                                .lineLimit(1)
                        }
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                }
            }
            .padding(.horizontal, 14)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
        }
    }

    private func row<Middle: View>(glyph: RatsGlyph, title: String, meta: String,
                                   @ViewBuilder middle: () -> Middle) -> some View {
        HStack(alignment: .top, spacing: 12) {
            RatsIcon(glyph, size: 14)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 36, height: 36)
                .background(RatsColor.primary.opacity(0.08), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            VStack(alignment: .leading, spacing: 5) {
                Text(title)
                    .font(RatsFont.body(15, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(2)
                    .multilineTextAlignment(.leading)
                middle()
                Text(meta)
                    .font(RatsFont.body(11.5))
                    .foregroundStyle(RatsColor.muted)
                    .lineLimit(1)
            }
            Spacer(minLength: 4)
            RatsIcon(.chevronRight, size: 13)
                .foregroundStyle(RatsColor.muted)
                .padding(.top, 10)
        }
        .padding(.vertical, 13)
        .contentShape(Rectangle())
    }

    /// The text when open; closed, two grey bars where it would be — the
    /// note is there, only sealed.
    @ViewBuilder
    private func preview(for note: NoteEntry) -> some View {
        let id = Self.id(note)
        if model.notesKey == nil {
            VStack(alignment: .leading, spacing: 5) {
                Capsule().fill(RatsColor.separator).frame(height: 8)
                Capsule().fill(RatsColor.separator).frame(width: 150, height: 8)
            }
            .padding(.vertical, 3)
            .accessibilityLabel("Verschlossen")
        } else if let text = previews[id], !text.isEmpty {
            Text(text)
                .font(RatsFont.body(13))
                .foregroundStyle(RatsColor.bodyText)
                .lineLimit(2)
                .multilineTextAlignment(.leading)
        } else {
            Text(previews[id] == nil ? "…" : "Leer")
                .font(RatsFont.body(13).italic())
                .foregroundStyle(RatsColor.muted)
        }
    }

    // MARK: Protection, export

    /// How they are protected — three plain sentences, no terms of the trade.
    private var protection: some View {
        VStack(alignment: .leading, spacing: 12) {
            MonoKicker("So sind sie geschützt")
            VStack(alignment: .leading, spacing: 11) {
                fact(.lock, "Verschlüsselt auf deinem Gerät, bevor sie gespeichert werden.")
                fact(.eyeOff, "Ratslotse sieht davon nur unlesbare Zeichen.")
                fact(.clock, "Öffnen mit \(DeviceUnlock.name). Nach fünf Minuten im Hintergrund wieder zu.")
            }
            Button { showsAccess = true } label: {
                HStack(spacing: 6) {
                    Text("Zugang verwalten")
                    RatsIcon(.chevronRight, size: 12)
                }
                .font(RatsFont.body(13, weight: .semibold))
                .foregroundStyle(RatsColor.primary)
                .frame(minHeight: 36)
            }
            .buttonStyle(RatsPlainButtonStyle())
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
    }

    private func fact(_ glyph: RatsGlyph, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            RatsIcon(glyph, size: 13)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 18)
            Text(text)
                .font(RatsFont.body(13.5))
                .foregroundStyle(RatsColor.bodyText)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    @ViewBuilder
    private var exportButton: some View {
        if let export {
            ShareLink(item: export) {
                RatsLabel("Datei teilen oder sichern", .download).frame(maxWidth: .infinity)
            }
            .buttonStyle(PrimaryButtonStyle())
        } else {
            Button { Task { await exportieren() } } label: {
                RatsLabel(exporting ? "Wird vorbereitet …" : "Alle als Datei sichern", .download)
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(exporting)
        }
    }

    // MARK: Wording

    private func glyph(_ kind: String) -> RatsGlyph { kind == "decision" ? .badgeCheck : .listOrdered }

    private func fallback(_ kind: String) -> String {
        kind == "decision" ? "Beschluss" : "Tagesordnungspunkt"
    }

    private func meta(_ target: NoteTarget?, kind: String, updatedAt: String, transcript: Bool) -> String {
        var teile: [String] = []
        if transcript { teile.append("Mitschrieb") }
        if let committee = target?.committee { teile.append(committee) }
        if let date = RatsDate.short(target?.sessionDate) { teile.append(date) }
        if teile.isEmpty || (teile == ["Mitschrieb"]) {
            teile.append("geändert \(RatsDate.short(updatedAt) ?? String(updatedAt.prefix(10)))")
        }
        return teile.joined(separator: " · ")
    }

    private func mitWem(_ note: SharedNotesListing.Note) -> String {
        let andere = note.members.filter { $0.userID != model.user?.id }.map(\.displayName)
        guard !andere.isEmpty else { return "Noch allein" }
        let erste = andere.prefix(2).joined(separator: ", ")
        return "Mit \(erste)" + (andere.count > 2 ? " +\(andere.count - 2)" : "")
    }

    private static func id(_ note: NoteEntry) -> String { "\(note.targetKind)|\(note.targetKey)|\(note.kind)" }

    // MARK: Steps

    /// A transcript stands where it was written: in „Mitlesen", at its item.
    private func open(_ note: NoteEntry) {
        if note.kind == NoteDraft.transcript, model.feature("mitlesen"), model.feature("mitschrieb"),
           case let .agendaItem(ksinr, item)? = PendingSharedNote.route(kind: note.targetKind, key: note.targetKey) {
            model.navigation.append(.followAlong(ksinr: ksinr, item: item))
        } else {
            open(kind: note.targetKind, key: note.targetKey)
        }
    }

    private func open(kind: String, key: String) {
        guard let route = PendingSharedNote.route(kind: kind, key: key) else { return }
        model.navigation.append(route)
    }

    private func load() async {
        if let owner = model.user?.id { model.restoreNotesKey(owner: owner) }
        do {
            let list: NoteList = try await model.api.get("/api/notes")
            if model.feature("notizen-teilen") {
                let listing: SharedNotesListing? = try? await model.api.get("/api/shared-notes")
                shared = (listing?.notes ?? []).sorted { $0.updatedAt > $1.updatedAt }
            }
            notes = list.notes.sorted { $0.updatedAt > $1.updatedAt }
            error = nil
            exportWeg()
            await schluesselPruefen()
            await entschluesseln()
        } catch {
            self.error = (error as? APIError)?.message ?? "Die Notizen lassen sich gerade nicht laden."
        }
    }

    /// All notes are sealed with the current key. If the one on this device is
    /// older („Neu anfangen" elsewhere), it opens none of them.
    private func schluesselPruefen() async {
        if let current = notes?.map(\.keyVersion).max() { await model.settleNotesKey(current: current) }
    }

    /// The file is a copy from the moment it was made, in plain text: it goes
    /// with the lock and as soon as the list is loaded again.
    private func exportWeg() {
        export = nil
        try? FileManager.default.removeItem(at: AppModel.notesExportFile)
    }

    /// The first lines of each note — decrypted here, never sent anywhere.
    private func entschluesseln() async {
        guard let dk = model.notesKey, let notes else { return }
        var neu: [String: String] = [:]
        for n in notes {
            let aad = NotesCrypto.aad(targetKind: n.targetKind, targetKey: n.targetKey, kind: n.kind)
            let document = NotesCrypto.decrypt(iv: n.iv, ciphertext: n.ciphertext, dk: dk, aad: aad)
                .flatMap { try? JSONDecoder().decode(NoteDocument.self, from: $0) }
            let text = document?.text.trimmingCharacters(in: .whitespacesAndNewlines)
                .replacingOccurrences(of: "\n", with: " ") ?? ""
            neu[Self.id(n)] = [document?.outcome.map(OutcomeBadge.label), text.isEmpty ? nil : text]
                .compactMap { $0 }.joined(separator: " · ")
        }
        previews = neu
    }

    /// All notes decrypted into one JSON file, the same shape as the web's
    /// download — then the share sheet decides where it goes.
    private func exportieren() async {
        exporting = true
        defer { exporting = false }
        if model.notesKey == nil, model.notesOnDevice { _ = await model.unlockNotesOnDevice() }
        await schluesselPruefen()
        guard let dk = model.notesKey, let notes else { return }
        let rows: [NotesExportRow] = notes.map { n in
            let aad = NotesCrypto.aad(targetKind: n.targetKind, targetKey: n.targetKey, kind: n.kind)
            let document = NotesCrypto.decrypt(iv: n.iv, ciphertext: n.ciphertext, dk: dk, aad: aad)
                .flatMap { try? JSONDecoder().decode(NoteDocument.self, from: $0) }
            let target = n.target?.title
                ?? (n.targetKind == "decision" ? "Beschluss \(n.targetKey)"
                    : "Punkt \(n.targetKey.replacingOccurrences(of: "|", with: " · "))")
            return NotesExportRow(ziel: target, art: n.kind == NoteDraft.transcript ? "Mitschrieb" : "Notiz",
                                  geaendert: n.updatedAt, text: document?.text,
                                  ergebnis: document?.outcome.map(OutcomeBadge.label))
        }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes]
        let url = AppModel.notesExportFile
        do {
            try encoder.encode(rows).write(to: url, options: [.atomic, .completeFileProtection])
            export = url
        } catch {
            self.error = "Die Datei ließ sich nicht schreiben."
        }
    }
}

private struct NotesExportRow: Encodable {
    let ziel: String
    let art: String
    let geaendert: String
    let text: String?
    /// Only in a transcript: what happened, in words.
    let ergebnis: String?
}
