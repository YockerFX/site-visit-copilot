import type { WeatherCondition } from './data'

/**
 * Minimal 4-corner look-through optics for Even Realities G2 (576x288).
 * Only razor-thin 1px corner L-ticks, a clean light-weight clock, and a tiny weather glyph.
 * Everything else stays #000000 (100% transparent on the glasses waveguide).
 */

const BRIGHT = '#ffffff'
const HIGH = '#c4c4c4'
const SUBTLE = '#686868'

function createCanvas(width: number, height: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    throw new Error('Canvas 2D context unavailable')
  }
  ctx.fillStyle = '#000000'
  ctx.fillRect(0, 0, width, height)
  return [canvas, ctx]
}

function canvasToPngBytes(canvas: HTMLCanvasElement): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error('Failed to encode canvas PNG'))
        return
      }
      blob
        .arrayBuffer()
        .then((buf) => resolve(new Uint8Array(buf)))
        .catch(reject)
    }, 'image/png')
  })
}

/**
 * Top-left corner (168 x 50):
 * Subtle 1px corner tick + clean thin modern 24h clock.
 */
export async function renderTopLeftClock(hh: string, mm: string): Promise<Uint8Array> {
  const w = 168
  const h = 50
  const [canvas, ctx] = createCanvas(w, h)

  // Subtle 1px top-left corner tick
  ctx.strokeStyle = SUBTLE
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(2.5, 14)
  ctx.lineTo(2.5, 2.5)
  ctx.lineTo(14, 2.5)
  ctx.stroke()

  // Clean light-weight digital clock
  ctx.fillStyle = BRIGHT
  ctx.font = '300 38px -apple-system, "SF Pro Display", "Helvetica Neue", Arial, sans-serif'
  ctx.textBaseline = 'top'
  ctx.fillText(`${hh}:${mm}`, 14, 7)

  return canvasToPngBytes(canvas)
}

function drawMinimalWeatherGlyph(
  ctx: CanvasRenderingContext2D,
  condition: WeatherCondition,
  cx: number,
  cy: number,
): void {
  ctx.strokeStyle = HIGH
  ctx.fillStyle = HIGH
  ctx.lineWidth = 1.3

  if (condition === 'clear') {
    ctx.beginPath()
    ctx.arc(cx, cy, 4.5, 0, Math.PI * 2)
    ctx.stroke()
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4
      ctx.beginPath()
      ctx.moveTo(cx + Math.cos(a) * 6.8, cy + Math.sin(a) * 6.8)
      ctx.lineTo(cx + Math.cos(a) * 9, cy + Math.sin(a) * 9)
      ctx.stroke()
    }
    return
  }

  if (condition === 'night') {
    ctx.beginPath()
    ctx.arc(cx - 1, cy, 6.5, 0.35 * Math.PI, 1.75 * Math.PI, false)
    ctx.arc(cx + 2.5, cy - 2, 5.2, 1.55 * Math.PI, 0.55 * Math.PI, true)
    ctx.closePath()
    ctx.stroke()
    return
  }

  // Soft minimal cloud outline
  ctx.beginPath()
  ctx.moveTo(cx - 7, cy + 3.5)
  ctx.lineTo(cx + 7, cy + 3.5)
  ctx.arc(cx + 6.5, cy + 0.5, 3, 0.5 * Math.PI, 1.5 * Math.PI, true)
  ctx.arc(cx + 1.5, cy - 2, 4.2, 0, Math.PI, true)
  ctx.arc(cx - 5.5, cy + 0.5, 3, 1.5 * Math.PI, 0.5 * Math.PI, true)
  ctx.closePath()
  ctx.stroke()

  if (condition === 'rain') {
    ctx.lineWidth = 1.1
    for (const dx of [-4, 0, 4]) {
      ctx.beginPath()
      ctx.moveTo(cx + dx, cy + 6)
      ctx.lineTo(cx + dx - 1.5, cy + 9.5)
      ctx.stroke()
    }
  } else if (condition === 'snow') {
    ctx.fillRect(cx - 4, cy + 7, 1.5, 1.5)
    ctx.fillRect(cx, cy + 8, 1.5, 1.5)
    ctx.fillRect(cx + 4, cy + 7, 1.5, 1.5)
  } else if (condition === 'storm') {
    ctx.beginPath()
    ctx.moveTo(cx + 1, cy + 4.5)
    ctx.lineTo(cx - 2, cy + 8)
    ctx.lineTo(cx + 1, cy + 8)
    ctx.lineTo(cx - 1, cy + 11.5)
    ctx.stroke()
  }
}

/**
 * Top-right corner (184 x 36):
 * Minimal weather glyph on the left + subtle 1px top-right corner tick.
 */
export async function renderTopRightCorner(
  condition: WeatherCondition,
  showIcon: boolean,
): Promise<Uint8Array> {
  const w = 184
  const h = 36
  const [canvas, ctx] = createCanvas(w, h)

  // Subtle 1px top-right corner tick
  ctx.strokeStyle = SUBTLE
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(w - 14, 2.5)
  ctx.lineTo(w - 2.5, 2.5)
  ctx.lineTo(w - 2.5, 14)
  ctx.stroke()

  if (showIcon) {
    drawMinimalWeatherGlyph(ctx, condition, 14, 20)
  }

  return canvasToPngBytes(canvas)
}

/**
 * Tiny 1px corner L-tick (24 x 24) for top or bottom corners.
 */
export async function renderCornerTick(
  corner: 'tl' | 'tr' | 'bl' | 'br',
): Promise<Uint8Array> {
  const w = 24
  const h = 24
  const [canvas, ctx] = createCanvas(w, h)

  ctx.strokeStyle = SUBTLE
  ctx.lineWidth = 1
  ctx.beginPath()
  if (corner === 'tl') {
    ctx.moveTo(2.5, 14)
    ctx.lineTo(2.5, 2.5)
    ctx.lineTo(14, 2.5)
  } else if (corner === 'tr') {
    ctx.moveTo(w - 14, 2.5)
    ctx.lineTo(w - 2.5, 2.5)
    ctx.lineTo(w - 2.5, 14)
  } else if (corner === 'bl') {
    ctx.moveTo(2.5, h - 14)
    ctx.lineTo(2.5, h - 2.5)
    ctx.lineTo(14, h - 2.5)
  } else {
    ctx.moveTo(w - 14, h - 2.5)
    ctx.lineTo(w - 2.5, h - 2.5)
    ctx.lineTo(w - 2.5, h - 14)
  }
  ctx.stroke()

  return canvasToPngBytes(canvas)
}

export async function renderBottomCorner(side: 'left' | 'right'): Promise<Uint8Array> {
  return renderCornerTick(side === 'left' ? 'bl' : 'br')
}
