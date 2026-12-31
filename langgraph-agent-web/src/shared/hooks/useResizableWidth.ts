/** 可拖动侧栏宽度 hook（参考 parlant-agent-web）：拖动/键盘微调/双击恢复默认并持久化。 */
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

const clampWidth = (value: number, min: number, max: number): number =>
  Math.min(max, Math.max(min, Math.round(value)))

export interface ResizableWidthOptions {
  defaultWidth?: number
  min?: number
  max?: number
}

export function useResizableWidth(key: string, options: ResizableWidthOptions = {}) {
  const { defaultWidth = 240, min = 180, max = 420 } = options
  const storageKey = `langgraph_rail_width:${key}`
  const [width, setWidth] = useState<number>(() => {
    try {
      const raw = localStorage.getItem(storageKey)
      const parsed = Number(raw)
      if (Number.isFinite(parsed)) return clampWidth(parsed, min, max)
    } catch {
      /* ignore */
    }
    return clampWidth(defaultWidth, min, max)
  })
  const [resizing, setResizing] = useState(false)
  const widthRef = useRef(width)
  widthRef.current = width
  const startXRef = useRef(0)
  const startWidthRef = useRef(width)

  const persist = useCallback((next: number) => {
    try {
      localStorage.setItem(storageKey, String(next))
    } catch {
      /* ignore */
    }
  }, [storageKey])

  const onPointerDown = useCallback((e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return
    e.preventDefault()
    startXRef.current = e.clientX
    startWidthRef.current = widthRef.current
    setResizing(true)
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    const onMove = (ev: globalThis.PointerEvent) => {
      const next = clampWidth(startWidthRef.current + ev.clientX - startXRef.current, min, max)
      setWidth(next)
      persist(next)
    }
    const onUp = () => {
      setResizing(false)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }, [max, min, persist])

  useEffect(() => () => {
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
  }, [])

  const onKeyDown = useCallback((e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const delta = e.key === 'ArrowLeft' ? -12 : 12
    setWidth((w) => {
      const next = clampWidth(w + delta, min, max)
      persist(next)
      return next
    })
  }, [max, min, persist])

  const reset = useCallback(() => {
    const next = clampWidth(defaultWidth, min, max)
    setWidth(next)
    persist(next)
  }, [defaultWidth, max, min, persist])

  return { width, min, max, resizing, onPointerDown, onKeyDown, onDoubleClick: reset }
}
