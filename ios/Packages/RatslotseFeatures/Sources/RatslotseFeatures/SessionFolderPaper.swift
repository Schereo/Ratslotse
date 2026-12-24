import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit
import WebKit

/// The folder on paper: A4 pages with numbers, to print, to file or to write
/// on in another app. Set as HTML, because that breaks a long list of rows
/// over pages by itself; the order of the rows is the display's
/// (`SessionFolder.Item.rows`). The rows are blocks with floats, not a table:
/// WebKit tears table rows apart in print, whatever `break-inside` says.
@MainActor
enum FolderPaper {
    enum Style {
        /// Dotted lines after every item.
        case lines
        /// The own notes in their place, by item number.
        case own([String: String])
        case plain
    }

    struct Failure: Error {}

    private static let folder = FileManager.default.temporaryDirectory.appendingPathComponent("mappe", isDirectory: true)

    /// Own notes stand in it in plain text: gone once shared, at the latest
    /// with the lock of the notes.
    static func clear() { try? FileManager.default.removeItem(at: folder) }

    static func write(_ data: SessionFolder, style: Style) async throws -> URL {
        clear()
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let name = "Sitzungsmappe \(Committee.short(data.committee)) \(data.sessionDate.prefix(10))"
            .replacingOccurrences(of: "/", with: "-")
        let file = folder.appendingPathComponent(name).appendingPathExtension("pdf")
        let pdf = try await PaperPress().print(FolderHTML(folder: data, style: style).page,
                                               footer: "Sitzungsmappe · \(Committee.short(data.committee)) · \(RatsDate.short(data.sessionDate) ?? "")")
        try pdf.write(to: file, options: [.atomic, .completeFileProtection])
        return file
    }
}

// MARK: - HTML

private struct FolderHTML {
    let folder: SessionFolder
    let style: FolderPaper.Style

    @MainActor var page: String {
        """
        <!doctype html><html lang="de"><head><meta charset="utf-8"><style>\(Self.css)</style></head><body>
        <header><p class="k">Sitzungsmappe · \(escaped([RatsDate.weekdayName(folder.sessionDate), RatsDate.short(folder.sessionDate),
            folder.sessionTime.map { "\($0.prefix(5)) Uhr" }].compactMap { $0 }.joined(separator: ", ")))</p>
        <h1>\(escaped(Committee.short(folder.committee)))</h1>
        \(folder.location.map { "<p>\(escaped($0))</p>" } ?? "")
        \(folder.summary.map { "<p class=\"s\">\(escaped($0))</p>" } ?? "")</header>
        <h2>Tagesordnung</h2>\(agenda)
        \(folder.sheets.map(sheet).joined())
        <p class="end">Automatisch aus den Unterlagen im Ratsinformationssystem zusammengestellt, Stand \(Date.now.formatted(.dateTime.locale(Locale(identifier: "de_DE")).day().month(.wide).year())). Verbindlich sind die Unterlagen. ratslotse.de/werkzeuge/mappe?ksinr=\(folder.ksinr)</p>
        </body></html>
        """
    }

    private var agenda: String {
        var stage: String?
        let rows = folder.agendaLines.map { line -> String in
            guard let item = line.first, let last = line.last else { return "" }
            // The heading of a stage never stands alone at the foot of a page.
            let heading = item.stage.flatMap { $0 == stage ? nil : "<p class=\"st\">\(escaped($0))</p>" } ?? ""
            stage = item.stage
            let number = line.count > 1 ? "\(item.itemNumber)–\(last.itemNumber.drop { !$0.isNumber })" : item.itemNumber
            var row = "<div class=\"n\">\(escaped(number))</div>"
            if item.facts == nil {
                row += "<div class=\"q\">\(escaped(line.map(\.shortTitle).joined(separator: " · ")))</div>"
            } else {
                let note = item.importantReason ?? item.summary
                row += "<div class=\"r\">\([item.typeLabel, item.costLabel].compactMap { $0 }.map(escaped).joined(separator: "<br>"))</div>"
                    + "<div class=\"t\"><b>\(escaped(item.shortTitle))</b>\(item.important ? " <span class=\"w\">wichtig</span>" : "")"
                    + (note.map { "<br><span class=\"q\">\(escaped($0))</span>" } ?? "") + "</div>"
            }
            return "<div class=\"keep\">\(heading)<div class=\"row\">\(row)</div></div>"
        }
        let closed = folder.closedCount == 0 ? "" :
            "<div class=\"row q\">Dazu \(folder.closedCount == 1 ? "ein Punkt" : "\(folder.closedCount) Punkte") in nichtöffentlicher Sitzung.</div>"
        return "<div class=\"a\">\(rows.joined())\(closed)</div>"
    }

    private func sheet(_ item: SessionFolder.Item) -> String {
        let kicker = [item.itemNumber, item.typeLabel, item.facts?.templateNumber.map { "Vorlage \($0)" }, item.stage].compactMap { $0 }
        let from = item.facts?.applicant ?? item.facts?.office
        let rows = item.rows.map {
            "<div class=\"row\"><div class=\"l\($0.accent ? " w" : "")\">\(escaped($0.label))</div>\(content($0.content))</div>"
        }
        // The title takes its first row along to the next page.
        return "<section class=\"f\"><div class=\"keep\"><div class=\"h\"><p class=\"k\">\(escaped(kicker.joined(separator: " · ")))</p><h3>\(escaped(item.shortTitle))</h3>"
            + (from.map { "<p class=\"q\">Von: \(escaped($0))</p>" } ?? "")
            + (item.summary.map { "<p>\(escaped($0))</p>" } ?? "") + "</div>\(rows.first ?? "")</div>"
            + rows.dropFirst().joined() + room(for: item) + "</section>"
    }

    private func room(for item: SessionFolder.Item) -> String {
        switch style {
        case .plain: return ""
        case .lines: return "<div class=\"nl\"><b>Notizen</b>" + String(repeating: "<i></i>", count: 4) + "</div>"
        case let .own(notes):
            guard let note = notes[item.itemNumber] else { return "" }
            return "<div class=\"own\"><b>Meine Notiz</b><p>\(escaped(note).replacingOccurrences(of: "\n", with: "<br>"))</p></div>"
        }
    }

    private func content(_ content: FolderRow.Content) -> String {
        switch content {
        case let .text(text):
            return "<p>\(escaped(text).replacingOccurrences(of: "\n", with: "<br>"))</p>"
        case let .statements(groups):
            return groups.map { group in
                (group.label.map { "<p class=\"q\">\(escaped($0))</p>" } ?? "") + list(group.statements.map { statement in
                    (RatsDate.short(statement.date).map { "<b>\(escaped($0)):</b> " } ?? "")
                        + escaped(statement.text) + source(statement.listNo, statement.page)
                })
            }.joined()
        case let .motions(motions):
            return list(motions.map { motion in
                (motion.applicants.isEmpty ? "" : "<b>\(escaped(motion.applicants.joined(separator: ", "))):</b> ")
                    + escaped(motion.text ?? motion.title)
                    + (motion.reason.map { " <span class=\"q\">\(escaped($0))</span>" } ?? "")
                    + source(motion.listNo, nil)
                    + (motion.outcome.map { " <b>\(escaped(OutcomeBadge.label(for: $0)))</b>" } ?? "")
            })
        case let .nextStops(stops):
            return list(stops.map { "\(escaped(RatsDate.short($0.sessionDate) ?? $0.sessionDate)) \(escaped($0.committee))" })
        case let .history(stations):
            return list(stations.map { station in
                "\(escaped(RatsDate.short(station.sessionDate) ?? station.sessionDate)) \(escaped(Committee.short(station.committee)))"
                    + (station.outcome.map { ", <b>\(escaped(OutcomeBadge.label(for: $0)))</b>" } ?? "")
                    + (station.vote.map { ", \(escaped(voteLabel($0)))" } ?? "")
                    + (station.text.map { "<br><span class=\"q\">\(escaped($0))</span>" } ?? "")
            })
        case let .documents(documents):
            return documents.map { document in
                "<p><span class=\"src\">[\(document.listNo)]</span> \(escaped(document.title))"
                    + (document.pages.map { " <span class=\"q\">· \($0 == 1 ? "1 Seite" : "\($0) Seiten")</span>" } ?? "") + "</p>"
            }.joined()
        }
    }

    private func list(_ entries: [String]) -> String {
        entries.count == 1 ? "<p>\(entries[0])</p>" : "<ul>" + entries.map { "<li>\($0)</li>" }.joined() + "</ul>"
    }

    private func source(_ number: Int?, _ page: Int?) -> String {
        guard let number else { return "" }
        return "&nbsp;<span class=\"src\">[\(number)\(page.map { ", S.&nbsp;\($0)" } ?? "")]</span>"
    }

    private func escaped(_ text: String) -> String {
        text.replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
            .replacingOccurrences(of: "\"", with: "&quot;")
    }

    private static let css = """
    *{box-sizing:border-box;margin:0;padding:0}
    body{font:9.5pt/1.42 -apple-system,sans-serif;color:#0d2132;-webkit-print-color-adjust:exact}
    h1{font-size:23pt;line-height:1.15;letter-spacing:-.01em;margin:2pt 0 3pt}
    h2{font-size:14pt;margin:16pt 0 4pt}h3{font-size:13pt;line-height:1.25;margin:2pt 0 3pt}
    .k{font-size:7.5pt;letter-spacing:.05em;text-transform:uppercase;color:#506474}
    .s{margin-top:6pt;font-size:10.5pt}.q{color:#506474}.w{color:#c2410c}
    .keep,.row{break-inside:avoid}.row{display:flow-root;padding:4pt 0}
    .a{border-top:1pt solid #0d2132}.a .row{padding-left:52pt;border-bottom:.5pt solid #dce5eb}
    .a .n{float:left;width:52pt;margin-left:-52pt;color:#506474;white-space:nowrap}
    .a .r{float:right;width:78pt;text-align:right;color:#506474}.a .t{margin-right:88pt}
    .st{padding:9pt 0 2pt;border-bottom:.5pt solid #dce5eb;font-size:7.5pt;letter-spacing:.05em;text-transform:uppercase;color:#506474}
    .a .w{font-size:8pt;font-weight:600}
    section{margin-top:18pt;border-top:1.5pt solid #0d2132;padding-top:6pt}.h{padding-bottom:4pt}
    .f .row{padding-left:104pt;border-top:.5pt solid #dce5eb}
    .f .l{float:left;width:92pt;margin-left:-104pt;font-weight:600;color:#506474}.f .l.w{color:#c2410c}
    .f p+p,.f ul+p,.f p+ul{margin-top:2pt}ul{padding-left:11pt}li+li{margin-top:2pt}
    .src{font-size:7.5pt;color:#506474;white-space:nowrap}
    .nl{break-inside:avoid;margin-top:5pt;color:#506474}.nl i{display:block;height:21pt;border-bottom:.75pt dotted #8a99a5}
    .own{break-inside:avoid;margin-top:6pt;border-left:2pt solid #f05a22;padding-left:8pt}
    .end{margin-top:22pt;border-top:.5pt solid #dce5eb;padding-top:5pt;font-size:7.5pt;color:#506474}
    """
}

// MARK: - From HTML to PDF

/// Lays HTML out on A4 pages. A web view of its own, never on screen and
/// without scripts.
@MainActor
private final class PaperPress: NSObject, WKNavigationDelegate {
    private var loaded: CheckedContinuation<Void, Error>?

    func print(_ html: String, footer: String) async throws -> Data {
        let configuration = WKWebViewConfiguration()
        configuration.defaultWebpagePreferences.allowsContentJavaScript = false
        configuration.websiteDataStore = .nonPersistent()
        let web = WKWebView(frame: CGRect(origin: .zero, size: PaperRenderer.paper.size), configuration: configuration)
        web.navigationDelegate = self
        try await withCheckedThrowingContinuation { continuation in
            loaded = continuation
            web.loadHTMLString(html, baseURL: nil)
        }
        let renderer = PaperRenderer(footer: footer)
        renderer.addPrintFormatter(web.viewPrintFormatter(), startingAtPageAt: 0)
        let count = renderer.numberOfPages
        guard count > 0 else { throw FolderPaper.Failure() }
        renderer.prepare(forDrawingPages: NSRange(location: 0, length: count))
        return UIGraphicsPDFRenderer(bounds: PaperRenderer.paper).pdfData { context in
            for page in 0..<count {
                context.beginPage()
                renderer.drawPage(at: page, in: PaperRenderer.paper)
            }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loaded?.resume()
        loaded = nil
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        loaded?.resume(throwing: error)
        loaded = nil
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        loaded?.resume(throwing: FolderPaper.Failure())
        loaded = nil
    }
}

private final class PaperRenderer: UIPrintPageRenderer {
    /// A4 in points.
    static let paper = CGRect(x: 0, y: 0, width: 595.2, height: 841.8)
    private let footer: String

    init(footer: String) {
        self.footer = footer
        super.init()
        footerHeight = 26
    }

    override var paperRect: CGRect { Self.paper }
    override var printableRect: CGRect { Self.paper.inset(by: UIEdgeInsets(top: 42, left: 42, bottom: 28, right: 42)) }

    override func drawFooterForPage(at pageIndex: Int, in footerRect: CGRect) {
        let attributes: [NSAttributedString.Key: Any] = [
            .font: UIFont.systemFont(ofSize: 7.5), .foregroundColor: UIColor(red: 0.31, green: 0.39, blue: 0.45, alpha: 1),
        ]
        // `footerRect` runs from edge to edge of the sheet.
        let line = footerRect.maxY - 10
        footer.draw(at: CGPoint(x: printableRect.minX, y: line), withAttributes: attributes)
        let number = "\(pageIndex + 1) / \(numberOfPages)"
        let width = number.size(withAttributes: attributes).width
        number.draw(at: CGPoint(x: printableRect.maxX - width, y: line), withAttributes: attributes)
    }
}

// MARK: - Sharing

/// Where the share sheet of the iPad points to.
@MainActor
final class ShareAnchor {
    weak var view: UIView?

    func share(_ file: URL, done: @escaping @MainActor () -> Void) {
        let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        sheet.completionWithItemsHandler = { _, _, _, _ in Task { @MainActor in done() } }
        var top = view?.window?.rootViewController
        while let next = top?.presentedViewController { top = next }
        guard let top, let view else { return }
        sheet.popoverPresentationController?.sourceView = view
        sheet.popoverPresentationController?.sourceRect = view.bounds
        top.present(sheet, animated: true)
    }
}

struct ShareAnchorView: UIViewRepresentable {
    let anchor: ShareAnchor

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.isUserInteractionEnabled = false
        anchor.view = view
        return view
    }

    func updateUIView(_ view: UIView, context: Context) { anchor.view = view }
}
