import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react"

export interface SegmentOption<T extends string> {
  id: T
  label: string
}

/**
 * Sliding Liquid Glass segmented control (macOS Tahoe / iOS 26 style).
 * Measures active button geometry and glides a single specular glass lens via GPU transform.
 */
export function LiquidSegment<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  size = "sm",
}: {
  options: SegmentOption<T>[]
  value: T
  onChange: (next: T) => void
  ariaLabel: string
  size?: "sm" | "md"
}) {
  const wrapRef = useRef<HTMLDivElement | null>(null)
  const btnRefs = useRef<Map<string, HTMLButtonElement>>(new Map())
  const [lens, setLens] = useState<{ x: number; w: number; ready: boolean }>({ x: 0, w: 0, ready: false })
  const hasMeasured = useRef(false)

  const measure = useCallback(() => {
    const el = btnRefs.current.get(value)
    if (!el) return
    const x = el.offsetLeft
    const w = el.offsetWidth
    if (w > 0) {
      setLens({ x, w, ready: hasMeasured.current })
      hasMeasured.current = true
    }
  }, [value])

  useLayoutEffect(() => {
    measure()
  }, [measure, options.length])

  useEffect(() => {
    const node = wrapRef.current
    if (!node || typeof ResizeObserver === "undefined") return
    const ro = new ResizeObserver(() => measure())
    ro.observe(node)
    return () => ro.disconnect()
  }, [measure])

  return (
    <div
      ref={wrapRef}
      className={`liquid-seg ${size === "md" ? "liquid-seg-md" : ""}`}
      role="tablist"
      aria-label={ariaLabel}
    >
      <span
        className={`liquid-seg-lens ${lens.ready ? "animate" : ""}`}
        aria-hidden="true"
        style={{
          width: lens.w,
          transform: `translate3d(${lens.x}px, 0, 0)`,
          opacity: lens.w > 0 ? 1 : 0,
        }}
      />
      {options.map((opt) => (
        <button
          key={opt.id}
          ref={(el) => {
            if (el) btnRefs.current.set(opt.id, el)
            else btnRefs.current.delete(opt.id)
          }}
          type="button"
          role="tab"
          className="liquid-seg-btn"
          aria-selected={value === opt.id}
          onClick={() => onChange(opt.id)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  )
}

/**
 * Lightweight pointer sheen handler for Liquid Glass panels.
 * Updates CSS custom properties directly on the DOM node (zero React re-renders).
 */
export function glassSheenHandlers() {
  return {
    onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
      const rect = e.currentTarget.getBoundingClientRect()
      const x = ((e.clientX - rect.left) / rect.width) * 100
      const y = ((e.clientY - rect.top) / rect.height) * 100
      e.currentTarget.style.setProperty("--gx", `${x.toFixed(1)}%`)
      e.currentTarget.style.setProperty("--gy", `${y.toFixed(1)}%`)
    },
  }
}

export function GlassStage({ viewKey, children }: { viewKey: string; children: ReactNode }) {
  return (
    <div key={viewKey} className="glass-stage">
      {children}
    </div>
  )
}
