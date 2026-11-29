import CoreGraphics
import Foundation
import UIKit

struct SignatureStroke: Equatable, Sendable {
    var points: [CGPoint]
}

/// One completed checklist step/zone inside the end-of-visit customer signature bundle.
struct SignableBundleStep: Identifiable, Hashable, Sendable {
    let id: String
    let index: Int
    let title: String
    let subtitle: String
    let highlights: [String]
    let photoCount: Int
    let completedItemCount: Int
    let totalItemCount: Int

    /// Builds the bundle of completed checklist zones for the customer to sign before closing out the visit.
    /// If no zone has captured items yet (e.g., during a quick walkthrough), includes all checklist zones so
    /// the customer can still review and sign the visit steps cleanly.
    static func buildSteps(from checklist: AuditChecklist, photos: [CapturedPhoto]) -> [SignableBundleStep] {
        let sortedZones = checklist.zones.sorted { $0.order < $1.order }
        let completedZones = sortedZones.filter { zone in
            zone.completedCount > 0 || photos.contains { photo in
                zone.slots.contains { $0.id == photo.slotId }
            }
        }
        let targetZones = completedZones.isEmpty ? sortedZones : completedZones

        if targetZones.isEmpty {
            return [
                SignableBundleStep(
                    id: "visit-overview",
                    index: 1,
                    title: "Site Visit Confirmation",
                    subtitle: "\(photos.count) photos captured",
                    highlights: ["General technical walkthrough completed on site."],
                    photoCount: photos.count,
                    completedItemCount: max(1, photos.count),
                    totalItemCount: max(1, photos.count)
                )
            ]
        }

        return targetZones.enumerated().map { offset, zone in
            let slotIds = Set(zone.slots.map(\.id))
            let zonePhotoCount = photos.filter { photo in
                guard let slotId = photo.slotId else { return false }
                return slotIds.contains(slotId)
            }.count

            var highlights: [String] = []
            for slot in zone.slots {
                if let choice = slot.selectedChoice, !choice.isEmpty {
                    highlights.append("\(slot.title): \(choice)")
                } else if let num = slot.numericAnswer {
                    let unit = slot.unit ?? ""
                    highlights.append("\(slot.title): \(String(format: "%.1f", num)) \(unit)".trimmingCharacters(in: .whitespaces))
                } else if let text = slot.textAnswer?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty {
                    highlights.append("\(slot.title): \(text)")
                } else if slot.status == .captured || slot.status == .verified {
                    highlights.append("\(slot.title) documented")
                } else if slot.status == .skipped, let reason = slot.skipReason {
                    highlights.append("\(slot.title) skipped (\(reason))")
                }
            }

            if highlights.isEmpty {
                highlights = zone.slots.prefix(3).map(\.title)
            }

            let summaryParts: [String] = [
                "\(zone.completedCount)/\(zone.slots.count) items",
                zonePhotoCount > 0 ? "\(zonePhotoCount) photo\(zonePhotoCount == 1 ? "" : "s")" : nil
            ].compactMap { $0 }

            return SignableBundleStep(
                id: zone.id,
                index: offset + 1,
                title: zone.title,
                subtitle: summaryParts.joined(separator: " · "),
                highlights: Array(highlights.prefix(4)),
                photoCount: zonePhotoCount,
                completedItemCount: zone.completedCount,
                totalItemCount: zone.slots.count
            )
        }
    }

    /// Builds signable bundle steps from the Voice AI ChecklistVisit blocks.
    static func buildSteps(from visit: ChecklistVisit) -> [SignableBundleStep] {
        let blocks = visit.template.blocks
        let populated = blocks.filter { block in
            let items = block.segments.flatMap(\.items)
            return items.contains { item in
                guard let st = visit.items[item.id] else { return false }
                return st.status == "filled" || !st.attachmentIds.isEmpty
            }
        }
        let targetBlocks = populated.isEmpty ? blocks : populated

        return targetBlocks.enumerated().map { offset, block in
            let items = block.segments.flatMap(\.items)
            let filled = items.compactMap { item -> (ItemDef, ItemState)? in
                guard let st = visit.items[item.id], st.status == "filled" else { return nil }
                return (item, st)
            }
            let highlights = filled.prefix(4).map { pair -> String in
                let value = pair.1.textValue ?? pair.1.value?.displayText ?? "Confirmed"
                return "\(pair.0.title): \(value)"
            }
            let photoCount = items.reduce(0) { acc, item in
                acc + (visit.items[item.id]?.attachmentIds.count ?? 0)
            }

            return SignableBundleStep(
                id: block.name,
                index: offset + 1,
                title: block.name,
                subtitle: "\(filled.count)/\(items.count) items confirmed",
                highlights: highlights.isEmpty ? items.prefix(3).map(\.title) : highlights,
                photoCount: photoCount,
                completedItemCount: filled.count,
                totalItemCount: items.count
            )
        }
    }
}

/// Persisted customer finger signature attached to a completed bundle step.
struct StepSignatureRecord: Identifiable, Hashable, Codable, Sendable {
    let id: String
    let visitId: String
    let stepId: String
    let stepTitle: String
    let signerName: String
    let signedAt: Date
    let localImagePath: String
    let strokeCount: Int

    var resolvedFileURL: URL {
        let direct = URL(fileURLWithPath: localImagePath)
        if FileManager.default.fileExists(atPath: direct.path) {
            return direct
        }
        let filename = direct.lastPathComponent
        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return appSupport
            .appendingPathComponent("SiteVisitData/media", isDirectory: true)
            .appendingPathComponent(filename)
    }
}

enum SignatureRenderer {
    /// Renders finger strokes as a crisp dark-ink PNG on white background for local storage and review cards.
    static func renderPNG(
        strokes: [SignatureStroke],
        canvasSize: CGSize = CGSize(width: 900, height: 340),
        inkColor: UIColor = UIColor(red: 17 / 255, green: 18 / 255, blue: 22 / 255, alpha: 1.0)
    ) -> Data? {
        let nonEmpty = strokes.filter { !$0.points.isEmpty }
        guard !nonEmpty.isEmpty, canvasSize.width > 10, canvasSize.height > 10 else { return nil }

        let format = UIGraphicsImageRendererFormat()
        format.scale = 2.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: canvasSize, format: format)

        return renderer.pngData { context in
            let cg = context.cgContext
            cg.setFillColor(UIColor.white.cgColor)
            cg.fill(CGRect(origin: .zero, size: canvasSize))

            cg.setStrokeColor(inkColor.cgColor)
            cg.setFillColor(inkColor.cgColor)
            cg.setLineWidth(3.2)
            cg.setLineCap(.round)
            cg.setLineJoin(.round)

            for stroke in nonEmpty {
                let pts = stroke.points
                if pts.count == 1, let p = pts.first {
                    cg.fillEllipse(in: CGRect(x: p.x - 1.8, y: p.y - 1.8, width: 3.6, height: 3.6))
                    continue
                }
                cg.beginPath()
                cg.move(to: pts[0])
                if pts.count == 2 {
                    cg.addLine(to: pts[1])
                } else {
                    for i in 1 ..< pts.count {
                        let prev = pts[i - 1]
                        let curr = pts[i]
                        let mid = CGPoint(x: (prev.x + curr.x) / 2, y: (prev.y + curr.y) / 2)
                        cg.addQuadCurve(to: mid, control: prev)
                    }
                    if let last = pts.last {
                        cg.addLine(to: last)
                    }
                }
                cg.strokePath()
            }
        }
    }
}
