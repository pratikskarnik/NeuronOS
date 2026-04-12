/**
 * TerminalPanel — live terminal output viewer.
 *
 * Shows raw stdout/stderr from shell tool calls in real time.
 * Monospace, green-on-dark, auto-scrolls, max 500 lines, clearable.
 * Height is drag-resizable via the resize handle at the top.
 */
import { X, TerminalSquare, Minimize2, Maximize2 } from 'lucide-react'
import { useEffect, useRef, useState, useCallback } from 'react'

const MAX_LINES = 500

export default function TerminalPanel({ lines, onClear }) {
  const bottomRef = useRef(null)
  const [collapsed, setCollapsed] = useState(false)
  const [height, setHeight] = useState(200)
  const dragging = useRef(false)
  const dragStartY = useRef(0)
  const dragStartH = useRef(0)

  // Auto-scroll when new lines arrive
  useEffect(() => {
    if (!collapsed) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [lines, collapsed])

  // ── Drag-resize handler ────────────────────────────────────────────────────
  const onMouseDown = useCallback((e) => {
    dragging.current = true
    dragStartY.current = e.clientY
    dragStartH.current = height
    e.preventDefault()
  }, [height])

  useEffect(() => {
    const onMove = (e) => {
      if (!dragging.current) return
      const delta = dragStartY.current - e.clientY
      setHeight(Math.max(80, Math.min(600, dragStartH.current + delta)))
    }
    const onUp = () => { dragging.current = false }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [])

  // Trim to MAX_LINES
  const visibleLines = lines.slice(-MAX_LINES)

  return (
    <div
      className="border-t border-n-border bg-[#0d0d0d] flex flex-col"
      style={{ height: collapsed ? 36 : height }}
    >
      {/* ── Header ────────────────────────────────────────────────────────── */}
      <div
        className="resize-handle h-1 bg-n-border/50 hover:bg-n-accent/40 transition-colors flex-shrink-0"
        onMouseDown={onMouseDown}
      />
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-n-border flex-shrink-0">
        <div className="flex items-center gap-2 text-xs text-n-green">
          <TerminalSquare size={13} />
          <span className="font-semibold tracking-wide">TERMINAL OUTPUT</span>
          {lines.length > 0 && (
            <span className="text-n-muted">({visibleLines.length} lines)</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={onClear}
            className="text-n-muted hover:text-n-red transition-colors text-[10px] flex items-center gap-1"
          >
            <X size={11} /> clear
          </button>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="text-n-muted hover:text-n-text transition-colors"
          >
            {collapsed ? <Maximize2 size={13} /> : <Minimize2 size={13} />}
          </button>
        </div>
      </div>

      {/* ── Output ────────────────────────────────────────────────────────── */}
      {!collapsed && (
        <div className="flex-1 overflow-y-auto p-3 font-mono text-xs leading-5 text-n-green">
          {visibleLines.length === 0 ? (
            <span className="text-n-muted italic">
              No output yet. Shell command results will appear here.
            </span>
          ) : (
            visibleLines.map((line, i) => {
              const isError = line.startsWith('[stderr]') || line.startsWith('[error]')
              return (
                <div
                  key={i}
                  className={`whitespace-pre-wrap break-all ${
                    isError ? 'text-n-red' : 'text-n-green'
                  }`}
                >
                  {line}
                </div>
              )
            })
          )}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  )
}
