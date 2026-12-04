import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit

/// The majority calculator — the first of the council tools (`/werkzeuge`),
/// native since 12/2026 (Tim, 04.12.2026: "die Tools wären in der App auch
/// hilfreich").
///
/// The same page as `components/werkzeuge/mehrheitsrechner.tsx`: pick a body,
/// set factions to "dabei" or "ohne", read off the seat arc, the possible
/// majorities and every body at a glance. **The server computes all of it**
/// (`MajorityCalculator`); this view only draws. The selection follows the
/// web's rules (`MajoritySelectionState`), so a shared link means the same
/// selection there.
struct MajorityCalculatorView: View {
    let model: AppModel

    @State private var selection = MajoritySelectionState()
    @State private var data: MajorityCalculator?
    @State private var error: String?
    @State private var showAllCoalitions = false
    @Environment(\.openURL) private var openURL

    /// So many coalitions show at once; the rest on request (as on the web).
    private static let firstCoalitions = 12

    var body: some View {
        ScrollViewReader { proxy in
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                header
                if !(model.user?.can("council_tools") ?? false) {
                    RatsEmptyState(
                        title: "Für Ratsmitglieder",
                        message: "Der Mehrheitsrechner gehört zu den Werkzeugen für die Ratsarbeit.",
                        symbol: .wrench)
                } else if let data {
                    content(data)
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                } else {
                    RatsLoadingState(message: "Die Mehrheiten werden gerechnet …")
                }
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 16)
            .frame(maxWidth: 760)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.page)
#if DEBUG
        // Visual QA: `RATSLOTSE_DEBUG_MAJORITIES_SECTION=blocks|coalitions|overview`
        // scrolls there once the numbers are in.
        .onChange(of: data != nil) { _, loaded in
            if loaded, let section = ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_MAJORITIES_SECTION"] {
                proxy.scrollTo(section, anchor: .top)
            }
        }
#endif
        }
        .task(id: selection) { await load() }
        // Opened by a link at a cold start, the account arrives after the
        // first try — which then returned without loading.
        .task(id: model.user?.id) { if data == nil { await load() } }
#if DEBUG
        .onAppear {
            // Visual QA: a selection without tapping (`simctl` cannot tap).
            let env = ProcessInfo.processInfo.environment
            if let raw = env["RATSLOTSE_DEBUG_MAJORITIES"], selection.isEmpty {
                let parts = raw.split(separator: "|", omittingEmptySubsequences: false).map(String.init)
                func list(_ i: Int) -> [String] {
                    parts.indices.contains(i) ? parts[i].split(separator: ",").map(String.init) : []
                }
                selection = MajoritySelectionState(body: list(2).first, dabei: list(0), ohne: list(1))
            }
        }
#endif
        .lottiPageTitle("Mehrheitsrechner", for: .majorities, model: model)
    }

    /// The title stands in the navigation bar; here only what the tool does.
    private var header: some View {
        Text("Welche Fraktionen und Gruppen zusammen eine Mehrheit haben — im Rat und in jedem Ausschuss.")
            .font(RatsFont.body(14))
            .foregroundStyle(RatsColor.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func load() async {
        guard model.user?.can("council_tools") ?? false else { return }
        do {
            // The previous state stays until the new one is there — otherwise
            // the whole arc would blink away on every tap.
            let loaded: MajorityCalculator = try await model.api.get(
                "/api/tools/majorities", query: selection.apiQuery)
            data = loaded
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    // MARK: Content

    @ViewBuilder
    private func content(_ data: MajorityCalculator) -> some View {
        if let body = data.body {
            let names = Dictionary(uniqueKeysWithValues: data.blocks.map { ($0.key, $0.short) })
            bodyPicker(data, body: body)
            arcCard(data, body: body, names: names)
            blocksCard(data, body: body).id("blocks")
            coalitionsCard(data, names: names).id("coalitions")
            overviewCard(data, current: body.key, names: names).id("overview")
            source(data, body: body)
        } else {
            RatsEmptyState(
                title: "Die Besetzung der Gremien ist noch nicht geladen",
                message: "Sie kommt aus dem Ratsinformationssystem und wird einmal in der Woche abgerufen.",
                symbol: .wrench)
        }
    }

    private func setBody(_ key: String, in data: MajorityCalculator) {
        showAllCoalitions = false
        selection.body = key == data.bodies.first?.key ? nil : key
    }

    private func bodyPicker(_ data: MajorityCalculator, body: MajorityBody) -> some View {
        HStack(spacing: 10) {
            Menu {
                // An inline picker marks the current body itself — no SF
                // Symbol needed (the app draws its icons from `RatsGlyph`).
                Picker("Gremium", selection: Binding(get: { body.key }, set: { setBody($0, in: data) })) {
                    ForEach(data.bodies) { option in
                        Text("\(option.short) · \(votesText(option.votes))").tag(option.key)
                    }
                }
                .pickerStyle(.inline)
            } label: {
                HStack(spacing: 8) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("GREMIUM")
                            .font(RatsFont.mono(9.5))
                            .tracking(0.8)
                            .foregroundStyle(RatsColor.muted)
                        Text(body.short)
                            .font(RatsFont.body(15, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 4)
                    RatsIcon(.chevronDown, size: 14)
                        .foregroundStyle(RatsColor.secondary)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(RatsColor.border))
            }
            .accessibilityLabel("Gremium: \(body.name)")

            if !selection.isEmpty {
                Button {
                    selection = MajoritySelectionState(body: selection.body)
                } label: {
                    RatsIcon(.rotateCcw, size: 16)
                        .foregroundStyle(RatsColor.secondary)
                        .frame(width: 44, height: 44)
                }
                .accessibilityLabel("Auswahl zurücksetzen")
            }
            if let url = selection.webURL() {
                ShareLink(item: url) {
                    RatsIcon(.share, size: 16)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 44, height: 44)
                }
                .accessibilityLabel("Auswahl teilen")
            }
        }
    }

    // MARK: The arc

    private func arcCard(_ data: MajorityCalculator, body: MajorityBody,
                         names: [String: String]) -> some View {
        let sel = data.selection
        return VStack(alignment: .leading, spacing: 12) {
            MajoritySeatArc(blocks: data.blocks, votes: body.votes, majority: body.majority,
                            front: sel.include, back: sel.exclude, title: body.name)
            Text(standText(sel, names: names, body: body))
                .font(RatsFont.body(14))
                .foregroundStyle(RatsColor.text)
                .multilineTextAlignment(.center)
                .frame(maxWidth: .infinity)
                .fixedSize(horizontal: false, vertical: true)
            if !data.partners.isEmpty {
                partners(data)
            }
            if !body.notes.isEmpty || !data.advisory.isEmpty {
                Rectangle().fill(RatsColor.boardBorder).frame(height: 1)
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(body.notes, id: \.self) { note in
                        Text(note)
                            .font(RatsFont.notice())
                            .foregroundStyle(RatsColor.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if !data.advisory.isEmpty {
                        Text("Beratend, ohne Stimme: " + data.advisory.map { m in
                            "\(m.short ?? m.role) (\(m.name))"
                        }.joined(separator: ", "))
                            .font(RatsFont.notice())
                            .foregroundStyle(RatsColor.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
        // The arc is the one picture of the page — on the board
        // (Anzeigetafel, Designsprache § 4), not one white card among many.
        .padding(RatsSpacing.lg)
        .background(RatsColor.board)
        .overlay(RoundedRectangle(cornerRadius: RatsRadius.panel, style: .continuous).stroke(RatsColor.boardBorder))
        .clipShape(RoundedRectangle(cornerRadius: RatsRadius.panel, style: .continuous))
    }

    /// The reading line under the arc — never empty, and it says what the
    /// selection gives (the same sentences as the web's `Stand`).
    private func standText(_ sel: MajoritySelection, names: [String: String],
                           body: MajorityBody) -> AttributedString {
        let dabei = germanList(sel.include.map { names[$0] ?? $0 })
        let ohne = germanList(sel.exclude.map { names[$0] ?? $0 })
        let votes = body.votes, majority = body.majority
        func bold(_ s: String) -> AttributedString {
            var a = AttributedString(s)
            a.font = RatsFont.body(14, weight: .semibold)
            return a
        }
        if !body.reachable {
            var text = AttributedString()
            if !sel.include.isEmpty { text += bold(dabei) + AttributedString(": \(sel.seats) von \(votes) Stimmen. ") }
            return text + AttributedString("Mehrheit ab \(majority) von \(votes) Stimmen — die Fraktionen haben hier "
                + "zusammen weniger, es braucht Stimmen der Mitglieder ohne Ratsmandat.")
        }
        if !sel.possible {
            return AttributedString("Ohne \(ohne) kommen höchstens \(sel.maxSeats) von \(votes) Stimmen zusammen — "
                + "für eine Mehrheit braucht es \(majority).")
        }
        if sel.include.isEmpty {
            return AttributedString("Mehrheit ab \(majority) von \(votes) Stimmen. Setze Fraktionen auf „dabei“ — "
                + "oder übernimm eine der möglichen Mehrheiten.")
        }
        if sel.hasMajority {
            let over = sel.seats - majority
            return bold(dabei) + AttributedString(" \(sel.include.count > 1 ? "kommen" : "kommt") auf \(sel.seats) "
                + "von \(votes) Stimmen — \(over == 0 ? "genau die Mehrheit" : "\(over) mehr als nötig").")
        }
        return bold(dabei) + AttributedString(": \(sel.seats) von \(votes) Stimmen — es "
            + "\(sel.missing == 1 ? "fehlt eine" : "fehlen \(sel.missing)") bis zur Mehrheit.")
    }

    /// Who could complete the majority: alone, or only together with others.
    /// A tap sets the block to "dabei".
    private func partners(_ data: MajorityCalculator) -> some View {
        let blocks = Dictionary(uniqueKeysWithValues: data.blocks.map { ($0.key, $0) })
        let alone = data.partners.filter(\.completes)
        let together = data.partners.filter { !$0.completes }
        return VStack(alignment: .leading, spacing: 8) {
            Rectangle().fill(RatsColor.boardBorder).frame(height: 1)
            if !alone.isEmpty {
                partnerRow(alone.count == 1 ? "Für die Mehrheit reicht:" : "Für die Mehrheit reicht jeweils:",
                           alone, blocks: blocks, dashed: false)
            }
            if !together.isEmpty {
                partnerRow(alone.isEmpty ? "In Frage kommen, nur zu mehreren:" : "Nur zusammen mit anderen:",
                           together, blocks: blocks, dashed: true)
            }
        }
    }

    private func partnerRow(_ title: String, _ list: [MajorityPartner],
                            blocks: [String: MajorityBlock], dashed: Bool) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title)
                .font(RatsFont.body(12.5))
                .foregroundStyle(RatsColor.secondary)
            FlowRow(spacing: 6) {
                ForEach(list, id: \.key) { partner in
                    if let block = blocks[partner.key] {
                        Button {
                            selection = selection.toggling(partner.key, to: .dabei)
                        } label: {
                            HStack(spacing: 6) {
                                PartyDot(block: block)
                                Text(block.short)
                                    .font(RatsFont.body(12.5, weight: .medium))
                                    .foregroundStyle(RatsColor.text)
                                Text("+\(partner.seats)")
                                    .font(RatsFont.body(12.5).monospacedDigit())
                                    .foregroundStyle(RatsColor.secondary)
                            }
                            .padding(.horizontal, 11)
                            .frame(height: 32)
                            .background(RatsColor.card, in: Capsule())
                            .overlay(Capsule().stroke(RatsColor.border,
                                                      style: StrokeStyle(lineWidth: 1, dash: dashed ? [3, 3] : [])))
                            .frame(minHeight: 44)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                        .accessibilityLabel("\(block.label) dazunehmen — zusammen \(partner.total) Stimmen")
                    }
                }
            }
        }
    }

    // MARK: The blocks

    private func blocksCard(_ data: MajorityCalculator, body: MajorityBody) -> some View {
        let sel = data.selection
        return VStack(alignment: .leading, spacing: 8) {
            Text("Fraktionen und Gruppen")
                .font(RatsFont.body(15, weight: .bold))
                .foregroundStyle(RatsColor.text)
            HStack(spacing: 10) {
                MajorityMeter(seats: sel.seats, votes: body.votes, majority: body.majority)
                Group {
                    if sel.include.isEmpty {
                        Text("Mehrheit ab \(body.majority)")
                    } else {
                        Text("\(sel.seats) von \(body.votes) · \(sel.hasMajority ? "Mehrheit" : missingText(sel.missing))")
                    }
                }
                .font(RatsFont.body(12.5).monospacedDigit())
                .foregroundStyle(RatsColor.secondary)
                .fixedSize()
            }
            VStack(spacing: 0) {
                ForEach(Array(data.blocks.enumerated()), id: \.element.key) { index, block in
                    if index > 0 { Divider().overlay(RatsColor.separator) }
                    blockRow(block, council: body.kind == "council",
                             completes: data.partners.contains { $0.key == block.key && $0.completes })
                }
            }
        }
        .ratsCard()
    }

    private func blockRow(_ b: MajorityBlock, council: Bool, completes: Bool) -> some View {
        let choice = selection.choice(for: b.key)
        return HStack(alignment: .center, spacing: 12) {
            PartyDot(block: b, size: 10)
            VStack(alignment: .leading, spacing: 2) {
                Text("\(Text(b.kind == "external" ? b.label : b.short).fontWeight(.semibold)) \(Text("· \(votesText(b.seats))").foregroundStyle(RatsColor.secondary))")
                    .font(RatsFont.body(14))
                    .foregroundStyle(choice == .ohne ? RatsColor.secondary : RatsColor.text)
                    .strikethrough(choice == .ohne)
                Group {
                    if completes {
                        Text("\(kindText(b))\(Text(" · damit reicht es").fontWeight(.medium).foregroundStyle(RatsColor.primary))")
                    } else {
                        Text(kindText(b))
                    }
                }
                .font(RatsFont.body(12))
                .foregroundStyle(RatsColor.secondary)
                // In a committee the names are the information; in the
                // council they would be thirteen.
                if !council && b.kind != "mayor" && !b.members.isEmpty {
                    Text(b.members.joined(separator: ", "))
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            Spacer(minLength: 4)
            if b.selectable {
                HStack(spacing: 4) {
                    choiceButton(b, .dabei, on: choice == .dabei)
                    choiceButton(b, .ohne, on: choice == .ohne)
                }
            } else {
                Text("zählt mit")
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
            }
        }
        .padding(.vertical, 10)
    }

    private func choiceButton(_ b: MajorityBlock, _ choice: MajorityChoice, on: Bool) -> some View {
        Button {
            selection = selection.toggling(b.key, to: choice)
        } label: {
            HStack(spacing: 4) {
                RatsIcon(choice == .dabei ? .check : .x, size: 12)
                Text(choice.rawValue)
                    .lineLimit(1)
                    .fixedSize()
            }
            .font(RatsFont.body(12.5, weight: .medium))
            .foregroundStyle(on ? (choice == .dabei ? RatsColor.primaryText : RatsColor.page) : RatsColor.secondary)
            .padding(.horizontal, 10)
            .frame(height: 34)
            .background(on ? (choice == .dabei ? RatsColor.primary : RatsColor.text) : RatsColor.card, in: Capsule())
            .overlay(Capsule().stroke(on ? Color.clear : RatsColor.border))
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityLabel("\(b.short) \(choice.rawValue)")
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    private func kindText(_ b: MajorityBlock) -> String {
        switch b.kind {
        case "group": return b.parties.isEmpty ? "Gruppe" : "Gruppe aus \(germanList(b.parties))"
        case "single": return b.label != b.short ? "Einzelmitglied · \(b.label)" : "Einzelmitglied"
        case "mayor":
            guard let name = b.members.first else { return "Oberbürgermeister" }
            return name.replacingOccurrences(of: #"^Oberbürgermeister(in)?\s+"#, with: "Oberbürgermeister · ",
                                             options: .regularExpression)
        case "external":
            return b.functions.map { $0.seats > 1 ? "\($0.seats) \($0.label)" : $0.label }.joined(separator: ", ")
        default: return b.label != b.short ? "Fraktion \(b.label)" : "Fraktion"
        }
    }

    // MARK: Coalitions

    private static let together = ["Allein", "Zu zweit", "Zu dritt", "Zu viert", "Zu fünft",
                                   "Zu sechst", "Zu siebt", "Zu acht"]

    private func coalitionsCard(_ data: MajorityCalculator, names: [String: String]) -> some View {
        let sel = data.selection
        let list = showAllCoalitions ? data.coalitions : Array(data.coalitions.prefix(Self.firstCoalitions))
        var groups: [CoalitionGroup] = []
        for k in list {
            if let last = groups.last, last.n == k.blocks.count {
                groups[groups.count - 1].items.append(k)
            } else {
                groups.append(CoalitionGroup(n: k.blocks.count, items: [k]))
            }
        }
        let dabei = germanList(sel.include.map { names[$0] ?? $0 })
        let intro: String
        if !(data.body?.reachable ?? true) {
            intro = "Hier kommt keine Kombination von Fraktionen auf eine Mehrheit: Die meisten Stimmen haben Mitglieder ohne Ratsmandat."
        } else if !sel.possible {
            intro = "Mit dieser Auswahl kommt keine Kombination auf eine Mehrheit."
        } else if sel.hasMajority {
            intro = "\(dabei) \(sel.include.count > 1 ? "haben" : "hat") schon eine Mehrheit."
        } else if !sel.include.isEmpty {
            intro = "Mit wem \(dabei) auf eine Mehrheit \(sel.include.count > 1 ? "kommen" : "kommt") — ohne Partner, die entbehrlich wären. Tippen übernimmt die Kombination."
        } else {
            intro = "Jede Kombination, aus der niemand wegfallen kann, ohne die Mehrheit zu verlieren. Tippen übernimmt sie."
        }
        let blocks = Dictionary(uniqueKeysWithValues: data.blocks.map { ($0.key, $0) })
        return VStack(alignment: .leading, spacing: 8) {
            Text("\(Text("Mögliche Mehrheiten").fontWeight(.bold)) \(Text("\(data.coalitions.count)").foregroundStyle(RatsColor.secondary))")
                .font(RatsFont.body(15))
                .foregroundStyle(RatsColor.text)
            Text(intro)
                .font(RatsFont.body(13))
                .foregroundStyle(RatsColor.secondary)
                .fixedSize(horizontal: false, vertical: true)
            ForEach(groups) { group in
                Text((Self.together[safe: group.n - 1] ?? "\(group.n) zusammen").uppercased())
                    .font(RatsFont.mono(9.5))
                    .tracking(0.8)
                    .foregroundStyle(RatsColor.muted)
                    .padding(.top, 4)
                ForEach(group.items, id: \.blocks) { k in
                    Button {
                        selection = selection.adopting(k.blocks)
                    } label: {
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            coalitionText(k, blocks: blocks, names: names, emphasizeAll: sel.include.isEmpty)
                                .frame(maxWidth: .infinity, alignment: .leading)
                            Text("\(k.seats)")
                                .font(RatsFont.body(14, weight: .semibold).monospacedDigit())
                                .foregroundStyle(RatsColor.text)
                            Text(k.surplus == 0 ? "genau" : "+\(k.surplus)")
                                .font(RatsFont.body(12).monospacedDigit())
                                .foregroundStyle(RatsColor.secondary)
                                .frame(width: 42, alignment: .leading)
                        }
                        .padding(.vertical, 8)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                }
            }
            if data.coalitions.count > Self.firstCoalitions {
                Button(showAllCoalitions ? "Weniger zeigen" : "Alle \(data.coalitions.count) zeigen") {
                    showAllCoalitions.toggle()
                }
                .font(RatsFont.body(14, weight: .semibold))
                .foregroundStyle(RatsColor.primary)
                .frame(minHeight: 44)
            }
        }
        .ratsCard()
    }

    private func coalitionText(_ k: MajorityCoalition, blocks: [String: MajorityBlock],
                               names: [String: String], emphasizeAll: Bool) -> Text {
        var text = Text("")
        for (i, key) in k.blocks.enumerated() {
            let block = blocks[key]
            let emphasized = emphasizeAll || k.added.contains(key)
            let name = Text(names[key] ?? key)
                .fontWeight(emphasized ? .semibold : .regular)
                .foregroundStyle(emphasized ? RatsColor.text : RatsColor.secondary)
            let dot = Text("●").foregroundStyle(block.map { partyColor($0.color, $0.colorDark) } ?? RatsColor.secondary)
            text = i == 0 ? Text("\(dot) \(name)") : Text("\(text)\(Text("  +  ").foregroundStyle(RatsColor.muted))\(dot) \(name)")
        }
        return text.font(RatsFont.body(14))
    }

    // MARK: Every body

    private func overviewCard(_ data: MajorityCalculator, current: String,
                              names: [String: String]) -> some View {
        let sel = data.selection
        let chosen = !sel.include.isEmpty
        let dabei = germanList(sel.include.map { names[$0] ?? $0 })
        return VStack(alignment: .leading, spacing: 8) {
            Text("In jedem Gremium")
                .font(RatsFont.body(15, weight: .bold))
                .foregroundStyle(RatsColor.text)
            Text(chosen
                 ? "Wo \(dabei) eine Mehrheit \(sel.include.count > 1 ? "haben" : "hat") — tippen wechselt ins Gremium."
                 : "Setze Fraktionen auf „dabei“: Dann steht hier, in welchen Gremien es für sie reicht.")
                .font(RatsFont.body(13))
                .foregroundStyle(RatsColor.secondary)
                .fixedSize(horizontal: false, vertical: true)
            VStack(spacing: 0) {
                ForEach(data.overview) { row in
                    Button {
                        setBody(row.key, in: data)
                    } label: {
                        VStack(alignment: .leading, spacing: 6) {
                            Text(row.short)
                                .font(RatsFont.body(13.5, weight: row.key == current ? .semibold : .regular))
                                .foregroundStyle(RatsColor.text)
                                .multilineTextAlignment(.leading)
                            HStack(spacing: 10) {
                                MajorityMeter(seats: row.seats, votes: row.votes, majority: row.majority)
                                Text(chosen ? "\(row.seats)/\(row.votes)" : "\(row.votes)")
                                    .font(RatsFont.body(12.5).monospacedDigit())
                                    .foregroundStyle(RatsColor.secondary)
                                    .frame(width: 44, alignment: .trailing)
                                overviewState(row, chosen: chosen)
                                    .frame(width: 112, alignment: .leading)
                            }
                        }
                        .padding(.horizontal, 8)
                        .padding(.vertical, 8)
                        .background(row.key == current ? RatsColor.primary.opacity(0.06) : Color.clear,
                                    in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityAddTraits(row.key == current ? .isSelected : [])
                }
            }
        }
        .ratsCard()
    }

    /// Dot + word (design language, results in lists): reicht, fehlt, geht nicht.
    private func overviewState(_ z: MajorityOverview, chosen: Bool) -> some View {
        var dot: Color?
        var word = "ab \(z.majority)"
        var muted = true
        if !z.reachable {
            word = "nur mit Weiteren"
        } else if !z.possible {
            word = "nicht möglich"; dot = RatsColor.secondary.opacity(0.5); muted = false
        } else if chosen && z.hasMajority {
            word = "Mehrheit"; dot = Color(red: 0.13, green: 0.77, blue: 0.37); muted = false
        } else if chosen {
            word = missingText(z.missing); dot = Color(red: 0.96, green: 0.62, blue: 0.04); muted = false
        }
        return HStack(spacing: 6) {
            if let dot { Circle().fill(dot).frame(width: 7, height: 7) }
            Text(word)
                .font(RatsFont.body(12, weight: muted ? .regular : .medium))
                .foregroundStyle(muted ? RatsColor.secondary : RatsColor.text)
                .lineLimit(1)
        }
    }

    // MARK: Source

    private func source(_ data: MajorityCalculator, body: MajorityBody) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Besetzung laut Ratsinformationssystem der Stadt Oldenburg"
                 + (data.asOf.flatMap { RatsDate.short($0) }.map { ", Stand \($0)" } ?? "")
                 + "; Größe der Gremien laut Ratsbeschlüssen vom 02.11.2026.")
                .font(RatsFont.metadata())
                .foregroundStyle(RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)
            if let url = URL(string: body.sourceURL) {
                Button {
                    openURL(url)
                } label: {
                    RatsLabel("\(body.short) im Ratsinfo", .externalLink, size: 12)
                        .font(RatsFont.body(12.5, weight: .medium))
                        .foregroundStyle(RatsColor.primary)
                }
                .frame(minHeight: 44)
            }
        }
    }

    private func votesText(_ n: Int) -> String { n == 1 ? "1 Stimme" : "\(n) Stimmen" }
    private func missingText(_ n: Int) -> String { n == 1 ? "1 fehlt" : "\(n) fehlen" }
}

// MARK: - Pieces

/// A party's colour from the server — the light one by day, the dark one by
/// night (CDU black would be a wall there).
func partyColor(_ light: String, _ dark: String) -> Color {
    Color(uiColor: UIColor { traits in
        UIColor(partyHex: traits.userInterfaceStyle == .dark ? dark : light) ?? .systemGray
    })
}

private extension UIColor {
    convenience init?(partyHex: String) {
        var text = partyHex.trimmingCharacters(in: .whitespaces)
        if text.hasPrefix("#") { text.removeFirst() }
        guard text.count == 6, let value = UInt32(text, radix: 16) else { return nil }
        self.init(red: CGFloat((value >> 16) & 0xFF) / 255, green: CGFloat((value >> 8) & 0xFF) / 255,
                  blue: CGFloat(value & 0xFF) / 255, alpha: 1)
    }
}

private struct PartyDot: View {
    let block: MajorityBlock
    var size: CGFloat = 8
    var body: some View {
        Circle()
            .fill(partyColor(block.color, block.colorDark))
            .frame(width: size, height: size)
            .accessibilityHidden(true)
    }
}

/// The share of the selection in all votes; the line marks the majority.
/// Primary colour, not party colours — it shows a sum, not a party.
struct MajorityMeter: View {
    let seats: Int
    let votes: Int
    let majority: Int

    var body: some View {
        GeometryReader { geo in
            let share = votes > 0 ? min(1, Double(seats) / Double(votes)) : 0
            let line = votes > 0 ? Double(majority) / Double(votes) : 0.5
            ZStack(alignment: .leading) {
                Capsule().fill(RatsColor.separator)
                Capsule().fill(RatsColor.primary)
                    .frame(width: geo.size.width * share)
                    .animation(RatsMotion.flow, value: share)
                RoundedRectangle(cornerRadius: 1)
                    .fill(RatsColor.signal)
                    .frame(width: 2, height: 12)
                    .offset(x: geo.size.width * line - 1)
            }
            .frame(height: 6)
            .frame(maxHeight: .infinity)
        }
        .frame(height: 12)
        .accessibilityHidden(true)
    }
}

/// One dot per seat, the middle line marks half. What is in sits on the left
/// and in colour; what is out on the right and hollow. Same geometry as the
/// web's `Sitzbogen` (`MajorityArc`).
struct MajoritySeatArc: View {
    let blocks: [MajorityBlock]
    let votes: Int
    let majority: Int
    let front: [String]
    let back: [String]
    let title: String

    var body: some View {
        let rows = MajorityArc.rows(for: votes)
        let inner = rows == 1 ? 1 : rows == 2 ? 0.62 : 0.48
        // Capped: with eleven seats in one row, every dot would grow past the
        // edge of the picture.
        let seats = MajorityArc.seats(votes, rows: rows, inner: inner)
        var owners: [MajorityBlock] = []
        for b in MajorityArc.seatingOrder(blocks, front: front, back: back) {
            owners.append(contentsOf: Array(repeating: b, count: b.seats))
        }
        let active = !front.isEmpty
        let inSeats = blocks.filter { front.contains($0.key) }.reduce(0) { $0 + $1.seats }
        let enough = inSeats >= majority

        return VStack(spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text("\(title) · \(votes) Stimmen".uppercased())
                    .lineLimit(1)
                Spacer(minLength: 8)
                Text("MEHRHEIT AB \(majority)").fixedSize()
            }
            .font(RatsFont.mono(9))
            .tracking(0.6)
            .foregroundStyle(RatsColor.muted)

            Canvas { ctx, size in
                let s = size.width / 2.16
                func point(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: (x + 0.08) * s, y: (y + 0.1) * s) }
                var line = Path()
                line.move(to: point(1, -0.08))
                line.addLine(to: point(1, 1 - inner + 0.1))
                ctx.stroke(line, with: .color(RatsColor.signal),
                           style: StrokeStyle(lineWidth: 0.008 * s, dash: [0.03 * s, 0.02 * s]))
                for (i, seat) in seats.enumerated() where i < owners.count {
                    let b = owners[i]
                    let r = min(seat.r, 0.072)
                    let out = back.contains(b.key)
                    let behind = active && !front.contains(b.key)
                    let color = partyColor(b.color, b.colorDark)
                    let c = point(seat.x, seat.y)
                    if out {
                        let rr = r * 0.82 * s
                        let rect = CGRect(x: c.x - rr, y: c.y - rr, width: 2 * rr, height: 2 * rr)
                        ctx.stroke(Path(ellipseIn: rect), with: .color(color.opacity(0.45)), lineWidth: r * 0.36 * s)
                    } else {
                        let rect = CGRect(x: c.x - r * s, y: c.y - r * s, width: 2 * r * s, height: 2 * r * s)
                        ctx.fill(Path(ellipseIn: rect), with: .color(color.opacity(behind ? 0.2 : 1)))
                    }
                }
                ctx.draw(Text("\(active ? inSeats : votes)")
                    .font(.system(size: 0.24 * s, weight: .bold).monospacedDigit())
                    .foregroundStyle(RatsColor.text), at: point(1, 0.82))
                ctx.draw(Text(active ? "von \(votes) · \(enough ? "Mehrheit" : missing(majority - inSeats))" : "Stimmen")
                    .font(.system(size: 0.07 * s).monospacedDigit())
                    .foregroundStyle(active && enough ? RatsColor.primary : RatsColor.secondary),
                         at: point(1, 1.0))
            }
            .aspectRatio(2.16 / 1.22, contentMode: .fit)
            .frame(maxWidth: 520)
            .frame(maxWidth: .infinity)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(title): " + blocks.map { "\($0.short) \($0.seats)" }.joined(separator: ", ")
                            + ". Mehrheit ab \(majority) von \(votes) Stimmen.")
    }

    private func missing(_ n: Int) -> String { n == 1 ? "1 fehlt" : "\(n) fehlen" }
}

/// Coalitions of the same size, under one heading ("Zu zweit", …).
private struct CoalitionGroup: Identifiable {
    var id: Int { n }
    let n: Int
    var items: [MajorityCoalition]
}

private extension Array {
    subscript(safe index: Int) -> Element? { indices.contains(index) ? self[index] : nil }
}
