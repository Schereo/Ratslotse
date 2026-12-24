import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The route of an item: where there is room (iPad in landscape), it opens
/// beside the agenda of its session instead of alone on a wide page.
struct AgendaItemRouteView: View {
    let model: AppModel
    let ksinr: Int
    let itemNumber: String

    var body: some View {
        GeometryReader { geometry in
            if geometry.size.width >= SessionDetailView.splitWidth, model.feature("punkt-seite") {
                SessionDetailView(model: model, ksinr: ksinr, tops: [],
                                  route: .agendaItem(ksinr: ksinr, item: itemNumber), selected: itemNumber)
            } else {
                AgendaItemDetailView(model: model, ksinr: ksinr, itemNumber: itemNumber)
            }
        }
    }
}

/// Ein Tagesordnungspunkt auf seiner eigenen Seite — wie im Web
/// (`app/(app)/council/punkt/`, Schalter `punkt-seite`): Kurzfassung,
/// Vorgeschichte, Unterlagen und „Meine Notiz" (Schalter `notizen`). Hat der
/// Punkt einen Beschluss, führt ein Hinweis dorthin.
///
/// Ohne den Schalter landet man beim Punkt in der Sitzung — dort, wo er heute
/// schon steht (wie die Web-Seite ohne Schalter).
struct AgendaItemDetailView: View {
    let model: AppModel
    let ksinr: Int
    let itemNumber: String

    @State private var detail: AgendaItemDetail?
    @State private var error: String?

    var body: some View {
        if !model.featuresLoaded {
            RatsLoadingState(message: "Punkt wird geladen …")
        } else if !model.feature("punkt-seite") {
            SessionRouteView(model: model, ksinr: ksinr, tops: [itemNumber])
        } else {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if let detail {
                            inhalt(detail, proxy: proxy)
                        } else if let error {
                            ErrorCard(message: error) { Task { await load() } }
                        } else {
                            RatsLoadingState(message: "Punkt wird geladen …")
                        }
                    }
                    .frame(maxWidth: 760, alignment: .leading)
                    .padding(20)
                    .frame(maxWidth: .infinity)
                }
                .scrollDismissesKeyboard(.interactively)
            }
            .background(RatsColor.page)
            .task(id: "\(ksinr)|\(itemNumber)") { await load() }
        }
    }

    @ViewBuilder
    private func inhalt(_ d: AgendaItemDetail, proxy: ScrollViewProxy) -> some View {
        let kicker = [d.item.itemNumber, d.courseItem.typeLabel, d.item.templateNumber.map { "Vorlage \($0)" },
                      "\(RatsDate.short(d.sessionDate) ?? d.sessionDate) · \(d.committee)"].compactMap { $0 }.joined(separator: " · ")
        VStack(alignment: .leading, spacing: 6) {
            Text(kicker.uppercased()).font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
            Text(d.courseItem.shortTitle).font(RatsFont.title(26)).foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
            if let applicant = d.courseItem.applicant {
                Text("Antrag: \(applicant)").font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            }
            // Not every result has a text in the report below: „Vertagt" and
            // „Zurückgezogen" often have none.
            if let result = d.videoResult {
                ResultLine(outcome: result.outcome, vote: result.vote, provisional: true)
                    .padding(.top, 2)
                    .accessibilityElement(children: .combine)
            }
        }

        if let id = d.decisionId {
            Button { model.navigation.append(.decision(id: id)) } label: {
                HStack {
                    Text("Zu diesem Punkt gibt es inzwischen einen Beschluss.").font(RatsFont.body(14))
                    Spacer()
                    RatsIcon(.arrowRight, size: 14)
                }
                .foregroundStyle(RatsColor.primary)
                .padding(12)
                .background(RatsColor.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            .buttonStyle(RatsPlainButtonStyle())
        }

        AskPanel(
            model: model,
            about: Self.askAbout(d),
            placeholder: "Deine Frage zu diesem Punkt …",
            screen: .agendaItem(ksinr: d.ksinr, itemNumber: d.item.itemNumber),
            fallbackQuestions: Self.askFallback(d),
            scroll: { id in withAnimation(RatsMotion.travel) { proxy.scrollTo(id, anchor: .top) } }
        )

        // The short version below only knows the template; the council may have
        // passed something else (21.12.2026: five cents instead of ten).
        if let report = d.reportText {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 6) {
                    Text(d.hasPreliminaryResult ? "So ist es ausgegangen" : "Aus der Sitzung")
                        .font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                    RatsIcon(.sparkles, size: 13).foregroundStyle(RatsColor.signal)
                        .accessibilityLabel("Automatisch erstellt")
                }
                Text(report).font(RatsFont.body(16)).foregroundStyle(RatsColor.bodyText)
                    .fixedSize(horizontal: false, vertical: true)
                Text("Automatisch aus der Live-Übertragung geschrieben. Verbindlich ist das Protokoll.")
                    .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .ratsCard()
        }

        // Der Kartentext kennt Vorlage und Anlagen, `summary` nur den Titel —
        // dieselbe Wahl wie im Web (Plan Vorlagen aufbereiten, Schritt 5).
        if let kurz = (d.item.socialText ?? d.item.summary), !kurz.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 6) {
                    Text(d.reportText != nil && d.courseItem.type != "report" ? "Der Vorschlag in Kürze" : "Das Wichtigste in Kürze")
                        .font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                    RatsIcon(.sparkles, size: 13).foregroundStyle(RatsColor.signal)
                        .accessibilityLabel("Automatisch erstellt")
                }
                Text(kurz).font(RatsFont.body(16)).foregroundStyle(RatsColor.bodyText)
                    .fixedSize(horizontal: false, vertical: true)
                if d.courseItem.important == true, let grund = d.courseItem.importantReason {
                    (Text("Warum wichtig: ").bold().foregroundColor(RatsColor.primary) + Text(grund))
                        .font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RatsColor.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                        .overlay(alignment: .leading) { Rectangle().fill(RatsColor.primary).frame(width: 3) }
                }
                Text("Automatisch erstellt. Verbindlich sind die Unterlagen im Ratsinfo.")
                    .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .ratsCard()
        }

        AgendaItemPapers(model: model, detail: d)

        if model.feature("notizen") {
            NoteCard(model: model, targetKind: "agenda_item", targetKey: "\(d.ksinr)|\(d.item.itemNumber)",
                     wofuer: "Punkt", title: d.courseItem.shortTitle, itemTitle: d.item.title)
        }
    }

    /// „zu Ö 6.1 und seinen 5 Unterlagen“ — as on the web (`FragDenRat`).
    static func askAbout(_ d: AgendaItemDetail) -> String {
        let n = d.documents.count
        let documents = n == 0 ? "" : n == 1 ? " und seiner Unterlage" : " und seinen \(n) Unterlagen"
        return "zu \(d.item.itemNumber)\(documents)"
    }

    static func askFallback(_ d: AgendaItemDetail) -> [String] {
        [
            PageQuestions.first,
            d.history.count > 1 ? "Was wurde dazu früher beschlossen?" : nil,
            d.courseItem.applicant != nil ? "Was sagt die Verwaltung zu diesem Antrag?" : nil,
            d.documents.contains { $0.kind == "template" } ? "Was kostet das?" : nil,
        ].compactMap { $0 }
    }

    private func load() async {
        error = nil
        do {
            let d: AgendaItemDetail = try await model.api.get("/api/council/session/\(ksinr)/item",
                                                              query: [URLQueryItem(name: "nr", value: itemNumber)])
            detail = d
        } catch {
            self.error = (error as? APIError)?.message ?? "Dieser Tagesordnungspunkt lässt sich gerade nicht laden."
        }
    }
}


/// What the documents of an item say, where it was before, and the documents
/// themselves — on its own page and while following the session.
struct AgendaItemPapers: View {
    let model: AppModel
    let detail: AgendaItemDetail

    var body: some View {
        let d = detail
        if model.feature("aus-den-unterlagen"), let dossier = d.dossier, !dossier.sections.isEmpty {
            DossierCard(dossier: dossier, amendments: model.feature("aenderungsantraege") ? (d.amendments ?? []) : [])
        } else if model.feature("aus-den-unterlagen"), let f = d.templateFields {
            AusDenUnterlagenCard(f: f)
            if model.feature("aenderungsantraege"), let a = d.amendments, !a.isEmpty {
                AmendmentsSection(amendments: a).ratsCard()
            }
        } else if model.feature("aenderungsantraege"), let a = d.amendments, !a.isEmpty {
            AmendmentsSection(amendments: a).ratsCard()
        }

        if d.history.count > 1 {
            VStack(alignment: .leading, spacing: 12) {
                MonoKicker("Vorgeschichte", trailing: "\(d.history.count) Stationen")
                ForEach(d.history) { s in
                    HStack(alignment: .top, spacing: 10) {
                        Circle().fill(s.current ? RatsColor.primary : RatsColor.border).frame(width: 9, height: 9).padding(.top, 5)
                        VStack(alignment: .leading, spacing: 4) {
                            Text("\(RatsDate.short(s.sessionDate) ?? s.sessionDate) · \(s.committee)\(s.current ? " · diese Sitzung" : "")")
                                .font(RatsFont.mono(10)).foregroundStyle(s.current ? RatsColor.primary : RatsColor.muted)
                            if let o = s.outcome { OutcomeBadge(o) }
                            if let t = s.text { Text(t).font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText) }
                            if let id = s.decisionId {
                                Button("Zum Beschluss") { model.navigation.append(.decision(id: id)) }
                                    .font(RatsFont.body(13, weight: .medium)).foregroundStyle(RatsColor.primary)
                            }
                        }
                    }
                }
            }
            .ratsCard()
        }

        if !d.documents.isEmpty {
            VStack(alignment: .leading, spacing: 10) {
                MonoKicker("Unterlagen", trailing: "\(d.documents.count)")
                ForEach(d.documents) { doc in
                    if let url = URL(string: doc.url) {
                        Link(destination: url) {
                            HStack(alignment: .top, spacing: 8) {
                                if let n = doc.listNo {
                                    Text("\(n)").font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted)
                                        .frame(minWidth: 18).padding(.vertical, 1)
                                        .background(RatsColor.border.opacity(0.5), in: RoundedRectangle(cornerRadius: 4))
                                }
                                VStack(alignment: .leading, spacing: 2) {
                                    if let t = doc.docType, let wort = DokumentArt.wort[t] {
                                        Text(wort + ((doc.applicants ?? []).isEmpty ? "" : " · " + (doc.applicants ?? []).joined(separator: ", ")))
                                            .font(RatsFont.body(11, weight: .medium)).foregroundStyle(RatsColor.muted)
                                    }
                                    Text(doc.label).font(RatsFont.body(14, weight: .medium)).multilineTextAlignment(.leading)
                                    if let p = doc.pages { Text("\(p) \(p == 1 ? "Seite" : "Seiten")").font(RatsFont.body(12)).foregroundStyle(RatsColor.muted) }
                                }
                                Spacer()
                                RatsIcon(.externalLink, size: 13)
                            }
                            .foregroundStyle(RatsColor.primary)
                        }
                    }
                }
            }
            .ratsCard()
        }
    }
}


/// „Aus den Unterlagen" — wie im Web (`components/session/aus-den-unterlagen.tsx`):
/// amtlicher Wortlaut aus der Vorlage, als Zitat gesetzt und ohne KI-Zeichen.
private struct AusDenUnterlagenCard: View {
    let f: AgendaItemDetail.TemplateFields
    @State private var vorschlagOffen = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text("Aus den Unterlagen").font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                Spacer()
                if let nr = f.templateNumber, let s = f.documentUrl, let url = URL(string: s) {
                    Link(destination: url) {
                        HStack(spacing: 4) {
                            Text("Vorlage \(nr)").font(RatsFont.body(13))
                            RatsIcon(.externalLink, size: 12)
                        }
                        .foregroundStyle(RatsColor.secondary)
                    }
                }
            }
            if let v = f.proposedDecision {
                abschnitt("Was beschlossen werden soll") {
                    zitat(v, lineLimit: vorschlagOffen ? nil : 6)
                    if v.count > 420 {
                        Button(vorschlagOffen ? "Weniger zeigen" : "Ganzen Wortlaut zeigen") { vorschlagOffen.toggle() }
                            .font(RatsFont.body(13, weight: .medium)).foregroundStyle(RatsColor.primary)
                    }
                }
            }
            if !f.motions.isEmpty {
                abschnitt(f.motions.count == 1 ? "Antrag dazu" : "\(f.motions.count) Anträge dazu") {
                    ForEach(f.motions) { m in
                        if let s = m.url, let url = URL(string: s) {
                            Link(destination: url) { antrag(m) }
                        } else {
                            antrag(m)
                        }
                    }
                }
            }
            if let c = f.cost {
                abschnitt("Was es kostet") {
                    if c.status == "none" {
                        Text("Laut Vorlage keine Kosten.").font(RatsFont.body(15)).foregroundStyle(RatsColor.bodyText)
                    } else {
                        zitat(c.text, lineLimit: nil)
                    }
                }
            }
            if let k = f.climate {
                abschnitt("Klima-Check") {
                    if let r = k.relevant {
                        Text(r ? "Klimarelevant" : "Laut Vorlage nicht klimarelevant")
                            .font(RatsFont.body(14, weight: .medium)).foregroundStyle(RatsColor.text)
                    }
                    zitat(k.text, lineLimit: 4)
                }
            }
            if let amt = f.office {
                abschnitt("Federführung") {
                    Text(amt).font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                }
            }
        }
        .ratsCard()
    }

    private func abschnitt<C: View>(_ titel: String, @ViewBuilder _ inhalt: () -> C) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            MonoKicker(titel)
            inhalt()
        }
    }

    private func zitat(_ text: String, lineLimit: Int?) -> some View {
        Text("„\(text.trimmingCharacters(in: .whitespacesAndNewlines))“")
            .font(RatsFont.body(15)).foregroundStyle(RatsColor.bodyText)
            .lineLimit(lineLimit)
            .fixedSize(horizontal: false, vertical: true)
            .padding(.leading, 10)
            .overlay(alignment: .leading) { Rectangle().fill(RatsColor.border).frame(width: 2) }
    }

    private func antrag(_ m: AgendaItemDetail.TemplateFields.Motion) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Circle().fill(RatsColor.primary).frame(width: 7, height: 7).padding(.top, 6)
            VStack(alignment: .leading, spacing: 2) {
                if !m.applicants.isEmpty {
                    Text(m.applicants.joined(separator: ", ")).font(RatsFont.body(14, weight: .semibold)).foregroundStyle(RatsColor.text)
                }
                Text(m.label).font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText).multilineTextAlignment(.leading)
            }
            Spacer(minLength: 0)
            if m.url != nil { RatsIcon(.externalLink, size: 12).foregroundStyle(RatsColor.muted) }
        }
        .padding(10)
        .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
    }
}


enum DokumentArt {
    static let wort: [String: String] = [
        "template": "Vorlage", "amendment": "Änderungsantrag", "motion": "Antrag", "report_request": "Berichtsantrag",
        "synopsis": "Synopse", "statute": "Satzung/Regelwerk", "statement": "Stellungnahme", "objection_table": "Abwägung", "audit_report": "Prüfbericht", "plan": "Plan",
        "report": "Bericht/Anlage", "presentation": "Präsentation", "other": "Anlage",
    ]
}
