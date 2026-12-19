import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// Der Suchweg der KI-Frage: jeder Schritt mit seinem Ergebnis (seit 11/2026).
///
/// Texte und Ergebnisse baut der Server (`council/search_trail.py`), die
/// Reihenfolge der Rahmen legt `SearchTrail` im API-Paket aus — hier wird nur
/// angezeigt. Beim Warten steht die Liste offen neben Lotti; sobald die
/// Antwort schreibt, klappt sie zu einer Zeile über der Antwort zusammen.
///
/// Zeichen wie beim Fortschritt der Recherche: Haken grün für Erledigtes,
/// Spinner für den laufenden Schritt. Kommende Schritte gibt es nicht —
/// welche Kanäle eine Frage braucht, weiß erst der Server unterwegs.
struct SearchTrailList: View {
    let entries: [SearchTrailEntry]
    /// Der letzte Eintrag läuft noch.
    let isRunning: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            ForEach(entries) { entry in
                let active = isRunning && entry.id == entries.last?.id
                HStack(alignment: .top, spacing: 8) {
                    Group {
                        if active {
                            ProgressView()
                                .controlSize(.mini)
                                .tint(RatsColor.primary)
                        } else {
                            RatsIcon(.check, size: 12)
                                .foregroundStyle(RatsColor.success)
                        }
                    }
                    .frame(width: 14, height: 17)
                    .accessibilityHidden(true)

                    VStack(alignment: .leading, spacing: 2) {
                        Text(active ? "\(entry.text) …" : entry.text)
                            .font(RatsFont.body(13, weight: active ? .semibold : .regular))
                            .foregroundStyle(active ? RatsColor.bodyText : RatsColor.secondary)
                        if let detail = entry.detail {
                            Text(detail)
                                .font(RatsFont.body(12))
                                .foregroundStyle(RatsColor.secondary)
                                .lineLimit(3)
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                }
                .accessibilityElement(children: .combine)
                .accessibilityValue(active ? "läuft" : "erledigt")
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Die zugeklappte Zeile über der Antwort — oder mit `inCard` leise am Fuß einer Karte.
struct SearchTrailDisclosure: View {
    let entries: [SearchTrailEntry]
    let isRunning: Bool
    /// Auf einer weißen Karte braucht der aufgeklappte Kasten die getönte
    /// Bühnenfläche (`RatsColor.stage`), sonst verschwimmt Karte in Karte.
    var inCard: Bool = false
    /// `RATSLOTSE_DEBUG_TRAIL=open` klappt sie für die Sichtprobe auf; im
    /// Release liefert `ratsDebugValue` nichts.
    @State private var isExpanded = ratsDebugValue("RATSLOTSE_DEBUG_TRAIL") == "open"

    private var title: String {
        "Suchweg · \(entries.count) \(entries.count == 1 ? "Schritt" : "Schritte")"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button {
                isExpanded.toggle()
            } label: {
                HStack(spacing: 4) {
                    Text(title)
                    RatsIcon(.chevronDown, size: 11)
                        .rotationEffect(.degrees(isExpanded ? 180 : 0))
                }
                .font(RatsFont.body(12))
                .foregroundStyle(RatsColor.secondary)
                .frame(minHeight: 28)
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityLabel(title)
            .accessibilityValue(isExpanded ? "geöffnet" : "geschlossen")

            if isExpanded {
                let radius: CGFloat = inCard ? 10 : 12
                SearchTrailList(entries: entries, isRunning: isRunning)
                    .padding(12)
                    .background(inCard ? RatsColor.stage : RatsColor.card)
                    .overlay(RoundedRectangle(cornerRadius: radius).stroke(RatsColor.border))
                    .clipShape(RoundedRectangle(cornerRadius: radius))
            }
        }
    }
}
