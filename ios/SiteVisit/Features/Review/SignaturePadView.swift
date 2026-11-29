import SwiftUI

/// Smooth finger-drawing canvas styled after the Reonic "Unterschrift" card:
/// pure white surface, 1 pt hairline border, subtle dotted baseline, smooth quadratic Bézier ink.
struct SignaturePadView: View {
    @Binding var strokes: [SignatureStroke]
    @Binding var canvasSize: CGSize
    var placeholder: String = "Sign here with your finger"

    @State private var activeStroke: [CGPoint] = []

    var hasSignature: Bool {
        !strokes.isEmpty || !activeStroke.isEmpty
    }

    var body: some View {
        GeometryReader { geo in
            ZStack {
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .fill(Color.white)

                // Subtle signature baseline & X mark
                VStack {
                    Spacer()
                    HStack(spacing: 8) {
                        Image(systemName: "xmark")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Color(hex: 0xC9C9CF))
                        Rectangle()
                            .stroke(
                                Color(hex: 0xD4D4D8),
                                style: StrokeStyle(lineWidth: 1, dash: [4, 4])
                            )
                            .frame(height: 1)
                    }
                    .padding(.horizontal, 22)
                    .padding(.bottom, 28)
                }

                if !hasSignature {
                    VStack(spacing: 6) {
                        Image(systemName: "hand.draw")
                            .font(.title2.weight(.medium))
                            .foregroundStyle(Color(hex: 0xA1A1AA))
                        Text(placeholder)
                            .font(ReonicTheme.Typography.subhead)
                            .foregroundStyle(Color(hex: 0x6B6B70))
                    }
                    .allowsHitTesting(false)
                }

                Canvas { context, _ in
                    let ink = Color(hex: 0x111216)
                    let style = StrokeStyle(lineWidth: 3.0, lineCap: .round, lineJoin: .round)
                    for stroke in strokes {
                        draw(points: stroke.points, in: &context, color: ink, style: style)
                    }
                    if !activeStroke.isEmpty {
                        draw(points: activeStroke, in: &context, color: ink, style: style)
                    }
                }
                .clipShape(RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous))
            }
            .overlay(
                RoundedRectangle(cornerRadius: ReonicTheme.Metrics.cardCornerRadius, style: .continuous)
                    .strokeBorder(
                        hasSignature ? ReonicTheme.Colors.accentIndigo.opacity(0.45) : ReonicTheme.Colors.border,
                        lineWidth: hasSignature ? 1.5 : 1
                    )
            )
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0, coordinateSpace: .local)
                    .onChanged { value in
                        let clamped = CGPoint(
                            x: min(max(0, value.location.x), geo.size.width),
                            y: min(max(0, value.location.y), geo.size.height)
                        )
                        if activeStroke.isEmpty {
                            activeStroke = [clamped]
                        } else if let last = activeStroke.last,
                                  hypot(clamped.x - last.x, clamped.y - last.y) >= 1.5 {
                            activeStroke.append(clamped)
                        }
                    }
                    .onEnded { _ in
                        if !activeStroke.isEmpty {
                            strokes.append(SignatureStroke(points: activeStroke))
                            activeStroke = []
                        }
                    }
            )
            .onAppear {
                canvasSize = geo.size
            }
            .onChange(of: geo.size) { _, newSize in
                canvasSize = newSize
            }
        }
    }

    private func draw(
        points: [CGPoint],
        in context: inout GraphicsContext,
        color: Color,
        style: StrokeStyle
    ) {
        guard !points.isEmpty else { return }
        if points.count == 1, let p = points.first {
            let dot = Path(ellipseIn: CGRect(x: p.x - 1.8, y: p.y - 1.8, width: 3.6, height: 3.6))
            context.fill(dot, with: .color(color))
            return
        }

        var path = Path()
        path.move(to: points[0])
        if points.count == 2 {
            path.addLine(to: points[1])
        } else {
            for index in 1 ..< points.count {
                let prev = points[index - 1]
                let curr = points[index]
                let mid = CGPoint(x: (prev.x + curr.x) / 2, y: (prev.y + curr.y) / 2)
                path.addQuadCurve(to: mid, control: prev)
            }
            if let last = points.last {
                path.addLine(to: last)
            }
        }
        context.stroke(path, with: .color(color), style: style)
    }
}
