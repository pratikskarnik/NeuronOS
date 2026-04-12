/**
 * useWebSocket — manages the NeuronOS WebSocket connection and message state.
 *
 * Message types received from the server:
 *   token          — streaming text token (appended to the current AI message)
 *   tool_start     — a tool call has begun  (adds a tool card to the message)
 *   tool_result    — a tool call completed  (updates the tool card with result)
 *   confirm_required — server needs user approval before proceeding
 *   error          — something went wrong
 *   done           — the agent has finished this turn
 *
 * Messages sent to the server:
 *   { type: "message", content: "..." }    — user chat message
 *   { type: "confirm", approved: true/false } — confirmation response
 */
import { useCallback, useEffect, useRef, useState } from 'react'

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws'

let _msgId = 0
const newId = () => `msg-${++_msgId}`

export function useWebSocket({ onConfirmRequired, onTerminalOutput } = {}) {
  const [messages, setMessages] = useState([])
  const [isConnected, setIsConnected] = useState(false)
  const [isThinking, setIsThinking] = useState(false)

  const wsRef = useRef(null)
  const reconnectTimer = useRef(null)
  const streamingMsgIdRef = useRef(null)

  // ── Stable refs for callbacks so the WS handler never goes stale ────────────
  const onConfirmRef = useRef(onConfirmRequired)
  const onTerminalRef = useRef(onTerminalOutput)
  onConfirmRef.current = onConfirmRequired
  onTerminalRef.current = onTerminalOutput

  // ── Handle incoming server messages ────────────────────────────────────────
  //
  // CRITICAL: streamingMsgIdRef.current is read OUTSIDE setMessages() so its
  // value is captured at the time the WS message arrives — not later when React
  // processes the queued state update.  Without this, React 18's automatic
  // batching causes a race: the `done` handler nulls the ref synchronously,
  // and all still-queued token updaters see null → no-op → lost tokens.
  // ────────────────────────────────────────────────────────────────────────────
  const handleServerMessage = useCallback((msg) => {
    // Capture ONCE at arrival time — safe from later mutation by `done`
    const streamId = streamingMsgIdRef.current

    switch (msg.type) {
      // ── Streaming text token ──────────────────────────────────────────────
      case 'token': {
        if (!streamId) break
        setMessages((prev) =>
          prev.map((m) =>
            m.id === streamId
              ? { ...m, content: m.content + msg.content }
              : m
          )
        )
        break
      }

      // ── Tool call starting ────────────────────────────────────────────────
      case 'tool_start': {
        if (!streamId) break
        const toolCall = {
          tool: msg.tool,
          args: msg.args,
          result: null,
          status: 'running',
        }
        onTerminalRef.current?.(`$ [tool: ${msg.tool}] ${JSON.stringify(msg.args, null, 2)}\n`)
        setMessages((prev) =>
          prev.map((m) =>
            m.id === streamId
              ? { ...m, toolCalls: [...m.toolCalls, toolCall] }
              : m
          )
        )
        break
      }

      // ── Tool call result ──────────────────────────────────────────────────
      case 'tool_result': {
        if (!streamId) break
        if (msg.tool === 'run_command' && msg.result?.stdout) {
          onTerminalRef.current?.(`${msg.result.stdout}`)
        }
        if (msg.tool === 'run_command' && msg.result?.stderr) {
          onTerminalRef.current?.(`[stderr] ${msg.result.stderr}`)
        }
        setMessages((prev) =>
          prev.map((m) => {
            if (m.id !== streamId) return m
            const toolCalls = [...m.toolCalls]
            const idx = toolCalls.findLastIndex(
              (t) => t.tool === msg.tool && t.status === 'running'
            )
            if (idx !== -1) {
              toolCalls[idx] = { ...toolCalls[idx], result: msg.result, status: 'done' }
            }
            return { ...m, toolCalls }
          })
        )
        break
      }

      // ── Confirmation required ─────────────────────────────────────────────
      case 'confirm_required': {
        setIsThinking(false)
        onConfirmRef.current?.(msg.message)
        break
      }

      // ── Error ─────────────────────────────────────────────────────────────
      case 'error': {
        setIsThinking(false)
        onTerminalRef.current?.(`[error] ${msg.message}\n`)
        if (streamId) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === streamId
                ? { ...m, content: m.content + `\n\n⚠️ Error: ${msg.message}`, streaming: false }
                : m
            )
          )
          streamingMsgIdRef.current = null
        }
        break
      }

      // ── Stream done ───────────────────────────────────────────────────────
      case 'done': {
        setIsThinking(false)
        if (streamId) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === streamId ? { ...m, streaming: false } : m
            )
          )
          streamingMsgIdRef.current = null
        }
        break
      }

      default:
        break
    }
  }, [])  // no deps needed — uses refs for everything

  // ── Connect / reconnect ─────────────────────────────────────────────────────
  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      setIsConnected(true)
      clearTimeout(reconnectTimer.current)
      console.info('[NeuronOS] WebSocket connected')
    }

    ws.onclose = () => {
      setIsConnected(false)
      setIsThinking(false)
      console.warn('[NeuronOS] WebSocket disconnected — reconnecting in 3s…')
      reconnectTimer.current = setTimeout(connect, 3000)
    }

    ws.onerror = (e) => {
      console.error('[NeuronOS] WebSocket error', e)
    }

    ws.onmessage = (event) => {
      let msg
      try {
        msg = JSON.parse(event.data)
      } catch {
        return
      }
      handleServerMessage(msg)
    }
  }, [handleServerMessage])

  // ── Send user message ───────────────────────────────────────────────────────
  const sendMessage = useCallback((text) => {
    if (!text.trim() || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return

    const userMsg = { id: newId(), role: 'user', content: text, toolCalls: [], streaming: false }
    setMessages((prev) => [...prev, userMsg])

    const assistantMsg = { id: newId(), role: 'assistant', content: '', toolCalls: [], streaming: true }
    streamingMsgIdRef.current = assistantMsg.id
    setMessages((prev) => [...prev, assistantMsg])
    setIsThinking(true)

    wsRef.current.send(JSON.stringify({ type: 'message', content: text }))
  }, [])

  // ── Send confirmation response ──────────────────────────────────────────────
  const sendConfirm = useCallback((approved) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return
    setIsThinking(true)
    wsRef.current.send(JSON.stringify({ type: 'confirm', approved }))
  }, [])

  // ── Connect on mount ────────────────────────────────────────────────────────
  useEffect(() => {
    connect()
    return () => {
      clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [connect])

  return { messages, isConnected, isThinking, sendMessage, sendConfirm }
}
