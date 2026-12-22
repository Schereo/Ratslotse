import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The Eckdaten under an answer: the latest cited decision with its vote, the
/// amount it names, what came after it and what is next — the counterpart of
/// `components/key-facts.tsx` on the web.
///
/// Which decision, which amount and which station the backend decides
/// (`council/akte_suche.py`, `key_facts`); the app only draws them. They come
/// with the end of the answer and stand below it: inserted above, they would
/// push the text down that is being read.
struct AnswerKeyFacts: Equatable {
    struct Amount: Equatable, Identifiable {
        /// The decision that names the amount.
        let id: Int
        let euros: Double
        let title: String
    }

    struct Station: Equatable {
        enum Kind: String {
            case decision, press, announced
        }

        let kind: Kind
        let date: String
        let title: String
        let committee: String?
        let outcome: String?
        let decisionID: Int?
        let url: URL?

        init?(_ value: JSONValue?) {
            guard let row = value?.object, let kind = Kind(rawValue: row["kind"]?.string ?? ""),
                  let date = row["date"]?.string, let title = row["title"]?.string else { return nil }
            self.kind = kind
            self.date = date
            self.title = title
            committee = row["committee"]?.string
            outcome = row["outcome"]?.string
            decisionID = row["decision_id"]?.int
            url = ExterneLinks.beleg(row["url"]?.string)
        }
    }

    let decisionID: Int
    let date: String
    let committee: String?
    let outcome: String?
    let title: String
    /// „mehrheitlich“ / „einstimmig“ — `nil` where the minutes do not say it.
    let vote: String?
    /// „18 Gegenstimmen“, „2 Enthaltungen“ — empty where nothing was counted.
    let counts: [String]
    let amounts: [Amount]
    private(set) var latest: Station?
    private(set) var next: Station?

    init?(_ value: JSONValue?) {
        guard let root = value?.object, let decision = root["decision"]?.object,
              let id = decision["decision_id"]?.int, let date = decision["date"]?.string,
              let title = decision["title"]?.string else { return nil }
        decisionID = id
        self.date = date
        self.title = title
        committee = decision["committee"]?.string
        outcome = decision["outcome"]?.string
        vote = decision["vote_label"]?.string.flatMap { $0.isEmpty ? nil : $0 }
        counts = (decision["vote_counts"]?.array ?? []).compactMap(\.string)
        amounts = (root["amounts"]?.array ?? []).compactMap { value in
            guard let row = value.object, let id = row["decision_id"]?.int,
                  case .number(let euros)? = row["amount_eur"] else { return nil }
            return Amount(id: id, euros: euros, title: row["title"]?.string ?? "")
        }
        latest = Station(root["latest"])
        next = Station(root["next"])
    }

    /// Without the stations the open timeline shows anyway: the same line twice
    /// in one view looks like a mistake (`without_station` in the backend
    /// drops the one the answer already names for the same reason).
    func without(shown stations: some Sequence<AnswerTimelineData.Station>) -> AnswerKeyFacts {
        let known = Set(stations.map { "\($0.kind.rawValue) \($0.date)" })
        func isNew(_ station: Station) -> Bool { !known.contains("\(station.kind.rawValue) \(station.date)") }
        var rest = self
        rest.latest = latest.flatMap { isNew($0) ? $0 : nil }
        rest.next = next.flatMap { isNew($0) ? $0 : nil }
        return rest
    }

    /// „57,3 Mio. €“, „850.000 €“ — rounded once, here, as on the web.
    static func euro(_ value: Double) -> String {
        let german = Locale(identifier: "de_DE")
        func number(_ value: Double, digits: Int) -> String {
            value.formatted(.number.precision(.fractionLength(0...digits))
                .rounded(rule: .toNearestOrAwayFromZero).locale(german))
        }
        return value >= 1_000_000 ? "\(number(value / 1_000_000, digits: 1)) Mio. €" : "\(number(value, digits: 0)) €"
    }
}

struct AnswerKeyFactsCard: View {
    let facts: AnswerKeyFacts
    let numberByID: [Int: Int]
    let model: AppModel
    /// Below this width „18 Gegenstimmen“ breaks in the middle. Two tiles fit
    /// next to each other on every iPhone, with large type they stack.
    @ScaledMetric(relativeTo: .body) private var tileWidth: CGFloat = 144

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            MonoKicker("Eckdaten")
            decision
            if hasVote || !facts.amounts.isEmpty {
                ViewThatFits(in: .horizontal) {
                    row { vote; amounts }
                    VStack(spacing: 8) { vote; row { amounts } }
                    VStack(spacing: 8) { vote; amounts }
                }
            }
            if facts.latest != nil || facts.next != nil {
                Rectangle().fill(RatsColor.separator).frame(height: 1)
                stations
            }
        }
        .ratsCard()
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Eckdaten")
    }

    /// The decision is the head of the card and needs no label: the badge says
    /// what it is.
    private var decision: some View {
        Button { model.navigation.append(.decision(id: facts.decisionID)) } label: {
            VStack(alignment: .leading, spacing: 5) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    meta(facts.date, facts.committee)
                    if let outcome = facts.outcome { OutcomeBadge(outcome) }
                }
                title(facts.title, id: facts.decisionID).lineLimit(4)
            }
            .multilineTextAlignment(.leading)
            .frame(maxWidth: .infinity, alignment: .leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
    }

    // MARK: Vote and amounts

    private var hasVote: Bool { facts.vote != nil || !facts.counts.isEmpty }

    /// Tiles of the same height next to each other.
    private func row(@ViewBuilder _ tiles: () -> some View) -> some View {
        HStack(alignment: .top, spacing: 8, content: tiles).fixedSize(horizontal: false, vertical: true)
    }

    @ViewBuilder
    private var vote: some View {
        if hasVote {
            tile("Abstimmung") {
                if let vote = facts.vote {
                    Text(vote.prefix(1).uppercased() + vote.dropFirst())
                        .font(RatsFont.body(17, weight: .semibold)).foregroundStyle(RatsColor.text)
                }
                if !facts.counts.isEmpty {
                    // Breaks only between two counts, never inside one.
                    Text(facts.counts.map { $0.replacingOccurrences(of: " ", with: "\u{00A0}") }.joined(separator: "\u{00A0}· "))
                        .font(RatsFont.body(13, weight: facts.vote == nil ? .semibold : .regular))
                        .foregroundStyle(facts.vote == nil ? RatsColor.text : RatsColor.secondary)
                }
            }
        }
    }

    private var amounts: some View {
        ForEach(facts.amounts) { amount in
            if amount.id == facts.decisionID {
                tile("Betrag") {
                    value(amount)
                    Text("größter Betrag im Beschlusstext")
                        .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                }
            } else {
                // Another decision of the same session: the tile leads to it.
                Button { model.navigation.append(.decision(id: amount.id)) } label: {
                    tile("Betrag", number: numberByID[amount.id]) {
                        value(amount)
                        Text(amount.title)
                            .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                            .lineLimit(2)
                    }
                }
                .buttonStyle(RatsPlainButtonStyle())
            }
        }
    }

    private func value(_ amount: AnswerKeyFacts.Amount) -> some View {
        Text(AnswerKeyFacts.euro(amount.euros))
            .font(RatsFont.title(22)).monospacedDigit().foregroundStyle(RatsColor.text)
    }

    private func tile(_ label: String, number: Int? = nil, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 5) {
                ReportKicker(text: label)
                // Not behind the title: there two lines cut it off.
                if let number {
                    Text(questionCitationLabel(number))
                        .font(RatsFont.body(13, weight: .semibold)).foregroundStyle(RatsColor.primary)
                        // The circled digits are taller than the label; the
                        // amounts of two tiles should share one line.
                        .padding(.vertical, -4)
                }
            }
            content()
        }
        .multilineTextAlignment(.leading)
        .fixedSize(horizontal: false, vertical: true)
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .frame(minWidth: tileWidth, idealWidth: tileWidth, maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(RatsColor.separator.opacity(0.6))
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    // MARK: Zuletzt, Als Nächstes

    private var stations: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let latest = facts.latest {
                ReportRailRow(
                    index: 0, isLast: facts.next == nil, dot: latest.kind == .decision ? .latest : .planned,
                    dashed: true
                ) { EmptyView() } content: {
                    station(latest, label: "Zuletzt", note: note(latest))
                }
            }
            if let next = facts.next {
                ReportRailRow(index: 1, isLast: true, dot: .planned) { EmptyView() } content: {
                    station(next, label: "Als Nächstes", note: "steht auf der Tagesordnung")
                }
            }
        }
    }

    private func note(_ latest: AnswerKeyFacts.Station) -> String? {
        switch latest.kind {
        case .announced: "stand auf der Tagesordnung, ein Ergebnis ist noch nicht protokolliert"
        case .press: "Pressemitteilung der Stadt"
        case .decision: nil
        }
    }

    @ViewBuilder
    private func station(_ station: AnswerKeyFacts.Station, label: String, note: String?) -> some View {
        let content = VStack(alignment: .leading, spacing: 3) {
            ReportKicker(text: label, color: RatsColor.primary)
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                meta(station.date, station.committee)
                if station.kind == .decision, let outcome = station.outcome { OutcomeBadge(outcome) }
            }
            title(station.title, id: station.decisionID)
                // Titles of motions run over six lines.
                .lineLimit(station.decisionID == nil ? 4 : 3)
            if let note {
                HStack(spacing: 5) {
                    Text(note).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    if station.url != nil { RatsIcon(.externalLink, size: 12).foregroundStyle(RatsColor.muted) }
                }
            }
        }
        .fixedSize(horizontal: false, vertical: true)
        .multilineTextAlignment(.leading)
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
        if let id = station.decisionID {
            Button { model.navigation.append(.decision(id: id)) } label: { content }
                .buttonStyle(RatsPlainButtonStyle())
        } else if let url = station.url {
            Link(destination: url) { content }.buttonStyle(RatsPlainButtonStyle())
        } else {
            content
        }
    }

    // MARK: Text

    private func meta(_ date: String, _ place: String?) -> some View {
        Text([RatsDate.short(date) ?? date, place].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
            .font(RatsFont.mono(12))
            .foregroundStyle(RatsColor.muted)
    }

    private func title(_ text: String, id: Int?) -> some View {
        Text(numbered(text, id: id))
            .font(RatsFont.body(15, weight: .semibold))
            .foregroundStyle(RatsColor.text)
    }

    /// The number of the footnote sits at the title, as in the text above.
    private func numbered(_ text: String, id: Int?) -> AttributedString {
        var title = AttributedString(text)
        if let id, let number = numberByID[id] {
            var label = AttributedString("\u{00A0}" + questionCitationLabel(number))
            label.foregroundColor = RatsColor.primary
            title.append(label)
        }
        return title
    }
}
