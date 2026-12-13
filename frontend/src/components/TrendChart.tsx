// A line over interviews, drawn as SVG (no chart library, nothing from the internet).
// Interviews are evenly spaced in order; the exact dates are in the tooltip and the table.
import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from 'react'

export interface TrendPoint {
  slot: number // which interview, 0 = oldest
  value: number
  label: string // the value as text, e.g. "3.6 / 5"
  when: string
  detail: string // e.g. "Based on 4 answers"
}

interface Props {
  name: string // for screen readers, e.g. "Overall score"
  points: TrendPoint[]
  slots: number // how many interviews the chart spans
  min: number
  max: number
  ticks?: number[] // labelled horizontal lines; leave out for a small chart
  height: number
}

const TOOLTIP_WIDTH = 168

export function TrendChart({ name, points, slots, min, max, ticks = [], height }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const element = box.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const labelled = ticks.length > 0
  const left = labelled ? 32 : 7
  const right = width - 8
  const top = 8
  const bottom = height - (labelled ? 24 : 8)
  const x = (slot: number) => (slots > 1 ? left + (slot / (slots - 1)) * (right - left) : (left + right) / 2)
  const y = (value: number) => bottom - ((value - min) / (max - min)) * (bottom - top)

  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(p.slot).toFixed(1)},${y(p.value).toFixed(1)}`).join('')
  const first = points[0]
  const last = points[points.length - 1]
  const shown = active === null ? null : points[active]

  function nearest(event: PointerEvent<HTMLDivElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left
    let best = 0
    points.forEach((p, i) => {
      if (Math.abs(x(p.slot) - at) < Math.abs(x(points[best].slot) - at)) best = i
    })
    setActive(best)
  }

  function move(event: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (step === undefined) return
    event.preventDefault()
    setActive((i) => Math.min(points.length - 1, Math.max(0, (i ?? points.length - 1) + step)))
  }

  return (
    <div
      ref={box}
      className="trend"
      style={{ height }}
      tabIndex={0}
      role="img"
      aria-label={`${name}: ${points.map((p) => `${p.label} on ${p.when}`).join(', ')}`}
      onPointerMove={nearest}
      onPointerDown={nearest}
      onPointerLeave={() => setActive(null)}
      onFocus={() => setActive(points.length - 1)}
      onBlur={() => setActive(null)}
      onKeyDown={move}
    >
      {width > 0 && (
        <svg width={width} height={height} aria-hidden="true">
          {ticks.map((t) => (
            <g key={t}>
              <line className="trend-grid" x1={left} x2={right} y1={y(t)} y2={y(t)} />
              <text className="trend-text" x={left - 8} y={y(t)} dy="0.32em" textAnchor="end">
                {t}
              </text>
            </g>
          ))}
          {!labelled &&
            [min, max].map((v) => (
              <line key={v} className="trend-grid" x1={left} x2={right} y1={y(v)} y2={y(v)} />
            ))}
          {labelled && (
            <>
              <text className="trend-text" x={left} y={height - 4}>
                {first.when}
              </text>
              {slots > 1 && (
                <text className="trend-text" x={right} y={height - 4} textAnchor="end">
                  {last.when}
                </text>
              )}
            </>
          )}
          {shown && (
            <line className="trend-cross" x1={x(shown.slot)} x2={x(shown.slot)} y1={top} y2={bottom} />
          )}
          <path className="trend-line" d={path} />
          {points.map((p, i) => (
            <circle
              key={p.slot}
              className="trend-dot"
              cx={x(p.slot)}
              cy={y(p.value)}
              r={i === active ? 5.5 : 4}
            />
          ))}
        </svg>
      )}
      {shown && (
        <div
          className="trend-tooltip"
          style={{
            width: TOOLTIP_WIDTH,
            left: Math.min(Math.max(0, x(shown.slot) - TOOLTIP_WIDTH / 2), Math.max(0, width - TOOLTIP_WIDTH)),
            bottom: height - y(shown.value) + 12,
          }}
        >
          <strong>{shown.label}</strong>
          <span>{shown.when}</span>
          <span>{shown.detail}</span>
        </div>
      )}
    </div>
  )
}
