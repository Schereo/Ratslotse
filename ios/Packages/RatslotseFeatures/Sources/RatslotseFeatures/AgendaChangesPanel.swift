import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Änderungen an der Tagesordnung“ on the session page: what was added,
/// changed or taken off since the invitation, each line leading to its item.
struct AgendaChangesPanel: View {
    let changes: [AgendaChange]
    /// Item numbers that have a row on this page.
    let jumpable: Set<String>
    let onJump: (String) -> Void
    let openAttachment: (AgendaAttachment) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 10) {
                RatsGlyphView(glyph: .history, color: RatsColor.warning)
                    .frame(width: 18, height: 18)
                    .frame(width: 34, height: 34)
                    .background(RatsColor.warningTint)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                VStack(alignment: .leading, spacing: 2) {
                    Text("Änderungen an der Tagesordnung")
                        .font(RatsFont.body(14, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                    Text("Neu hinzugefügte, geänderte oder entfernte Punkte")
                        .font(RatsFont.body(11))
                        .foregroundStyle(RatsColor.secondary)
                }
            }

            ForEach(Array(changes.enumerated()), id: \.offset) { index, change in
                if index > 0 { Divider().overlay(RatsColor.separator) }
                VStack(alignment: .leading, spacing: 8) {
                    MonoKicker(
                        index == 0 ? "Zuletzt geändert" : "Davor",
                        trailing: agendaChangeDateLabel(change.changedAt)
                    )
                    ForEach(Array(change.lines.enumerated()), id: \.offset) { _, line in
                        AgendaChangeLineRow(
                            line: line,
                            jumpTarget: line.top.flatMap { jumpable.contains($0) ? $0 : nil },
                            onJump: onJump,
                            openAttachment: openAttachment
                        )
                    }
                }
            }
        }
        .accessibilityElement(children: .contain)
    }
}

private struct AgendaChangeLineRow: View {
    let line: AgendaChangeLine
    /// The item to jump to, if it has a row on this page.
    let jumpTarget: String?
    let onJump: (String) -> Void
    let openAttachment: (AgendaAttachment) -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 9) {
            RoundedRectangle(cornerRadius: 2, style: .continuous)
                .fill(accent)
                .frame(width: 3)
            VStack(alignment: .leading, spacing: 5) {
                if let jumpTarget {
                    Button { onJump(jumpTarget) } label: {
                        HStack(alignment: .top, spacing: 6) {
                            text
                            RatsIcon(.chevronRight, size: 10)
                                .foregroundStyle(RatsColor.muted)
                                .padding(.top, 3)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityElement(children: .combine)
                    .accessibilityHint("Springt zum Punkt in der Tagesordnung")
                } else {
                    text.accessibilityElement(children: .combine)
                }
                ForEach(line.attachments) { attachment in
                    Button { openAttachment(attachment) } label: {
                        HStack(spacing: 6) {
                            RatsIcon(.paperclip, size: 10)
                            Text(attachment.label)
                                .font(RatsFont.body(11, weight: .semibold))
                                .lineLimit(1)
                                .truncationMode(.tail)
                        }
                        .foregroundStyle(RatsColor.primary)
                        .frame(maxWidth: .infinity, minHeight: 28, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Anlage öffnen: \(attachment.label)")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var text: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(line.label)
                    .font(RatsFont.body(12.5, weight: .semibold))
                    // Primary like the web: the head says that the line leads somewhere.
                    .foregroundStyle(jumpTarget != nil ? RatsColor.primary : RatsColor.text)
                    .strikethrough(isRemoved, color: RatsColor.muted)
                if line.isNonPublic {
                    Text("nichtöffentlich")
                        .font(RatsFont.mono(8.5, weight: .medium))
                        .foregroundStyle(RatsColor.muted)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 3)
                        .background(RatsColor.stage)
                        .clipShape(Capsule())
                }
            }
            Text(line.title)
                .font(RatsFont.body(12.5))
                .foregroundStyle(isRemoved ? RatsColor.muted : RatsColor.secondary)
                .strikethrough(isRemoved, color: RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)
                .multilineTextAlignment(.leading)
            if let detail = line.detail, !detail.isEmpty {
                Text(detail)
                    .font(RatsFont.body(10.5))
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .multilineTextAlignment(.leading)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var isRemoved: Bool { line.kind == "removed" }

    private var accent: Color {
        switch line.kind {
        case "new": RatsColor.success
        case "removed": RatsColor.danger
        case "changed", "moved", "template", "attachments": RatsColor.warning
        default: RatsColor.border
        }
    }
}

private func agendaChangeDateLabel(_ raw: String) -> String {
    let date = raw.count >= 10 ? String(raw.prefix(10)) : raw
    return RatsDate.short(date) ?? date
}
