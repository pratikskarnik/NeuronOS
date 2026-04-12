/**
 * ChatPanel — the main chat interface.
 *
 * Features:
 *  - User/assistant message bubbles with streaming token render
 *  - Collapsible tool call cards (tool_start → spinner, tool_result → output)
 *  - Code blocks with highlight.js syntax highlighting
 *  - Confirmation modal for destructive operations
 *  - Multi-line textarea, send on Ctrl+Enter
 *  - Auto-scroll to bottom on new content
 */
import hljs from 'highlight.js'
import {
  ChevronDown,
  ChevronRight,
  Cpu,
  Send,
  Terminal,
  CheckCircle2,
  XCircle,
  Loader2,
  ShieldAlert,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'

// ── Markdown-ish renderer ──────────────────────────────────────────────────────
// We do minimal rendering ourselves to avoid adding a heavy markdown dep.
function renderContent(text) {
  if (!text) return null

  // Split on code fences ```lang\n...\n```
  const parts = text.split(/(```[\w]*\n[\s\S]*?```|`[^`]+`)/g)

  return parts.map((part, i) => {
    // Fenced code block
    if (part.startsWith('```')) {
      const firstNewline = part.indexOf('\n')
      const lang = part.slice(3, firstNewline).trim() || 'plaintext'
      const code = part.slice(firstNewline + 1, -3)
      let highlighted
      try {
        highlighted = lang !== 'plaintext'
          ? hljs.highlight(code, { language: lang, ignoreIllegals: true }).value
          : hljs.highlightAuto(code).value
      } catch {
        highlighted = hljs.highlightAuto(code).value
      }
      return (
        <pre key={i} className="hljs rounded-lg overflow-x-auto my-2 text-xs">
          <code dangerouslySetInnerHTML={{ __html: highlighted }} />
        </pre>
      )
    }
    // Inline code
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={i} className="bg-n-border text-n-cyan px-1.5 py-0.5 rounded text-sm font-mono">
          {part.slice(1, -1)}
        </code>
      )
    }
    // Plain text — render newlines as <br>
    return (
      <span key={i}>
        {part.split('\n').map((line, j, arr) => (
          <span key={j}>
            {line}
            {j < arr.length - 1 && <br />}
          </span>
        ))}
      </span>
    )
  })
}

// ── ToolCard ──────────────────────────────────────────────────────────────────
function ToolCard({ toolCall }) {
  const [open, setOpen] = useState(false)
  const { tool, args, result, status } = toolCall

  const statusIcon =
    status === 'running' ? (
      <Loader2 size={14} className="text-n-yellow animate-spin" />
    ) : status === 'done' ? (
      <CheckCircle2 size={14} className="text-n-green" />
    ) : (
      <XCircle size={14} className="text-n-red" />
    )

  const resultText =
    result == null
      ? null
      : typeof result === 'string'
      ? result
      : JSON.stringify(result, null, 2)

  return (
    <div className="my-1 rounded-md border border-n-border bg-n-surface/60 text-xs overflow-hidden">
      <button
        className="w-full flex items-center gap-2 px-3 py-2 hover:bg-n-border/40 transition-colors text-left"
        onClick={() => setOpen((o) => !o)}
      >
        {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        <Terminal size={12} className="text-n-purple" />
        <span className="text-n-purple font-semibold">{tool}</span>
        <span className="text-n-muted truncate flex-1">
          {JSON.stringify(args).slice(0, 80)}
        </span>
        <span className="ml-auto flex-shrink-0">{statusIcon}</span>
      </button>

      {open && (
        <div className="border-t border-n-border px-3 py-2 space-y-2">
          {/* Args */}
          <div>
            <div className="text-n-muted mb-1 uppercase tracking-wider text-[10px]">Arguments</div>
            <pre className="text-n-cyan text-xs overflow-x-auto whitespace-pre-wrap break-all">
              {JSON.stringify(args, null, 2)}
            </pre>
          </div>

          {/* Result */}
          {resultText != null && (
            <div>
              <div className="text-n-muted mb-1 uppercase tracking-wider text-[10px]">Result</div>
              <pre className="text-n-green text-xs overflow-x-auto whitespace-pre-wrap break-all max-h-48">
                {resultText.length > 2000
                  ? resultText.slice(0, 2000) + '\n…(truncated)'
                  : resultText}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ── MessageBubble ─────────────────────────────────────────────────────────────
function MessageBubble({ message }) {
  const isUser = message.role === 'user'

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} mb-4`}>
      <div
        className={`max-w-[85%] rounded-xl px-4 py-3 text-sm leading-relaxed ${
          isUser
            ? 'bg-n-blue/20 border border-n-blue/30 text-n-text'
            : 'bg-n-surface border border-n-border text-n-text'
        }`}
      >
        {/* Tool call cards (assistant only) */}
        {message.toolCalls.length > 0 && (
          <div className="mb-2 space-y-1">
            {message.toolCalls.map((tc, i) => (
              <ToolCard key={i} toolCall={tc} />
            ))}
          </div>
        )}

        {/* Message content */}
        <div className={message.streaming && !message.content ? 'streaming-cursor' : ''}>
          {message.content ? (
            <span className={message.streaming ? 'streaming-cursor' : ''}>
              {renderContent(message.content)}
            </span>
          ) : message.streaming ? (
            <span className="text-n-muted italic text-xs">Thinking…</span>
          ) : null}
        </div>
      </div>
    </div>
  )
}

// ── ConfirmationModal ─────────────────────────────────────────────────────────
function ConfirmationModal({ message, onApprove, onReject }) {
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50">
      <div className="bg-n-surface border border-n-red/50 rounded-xl p-6 max-w-md w-full mx-4 shadow-2xl">
        <div className="flex items-start gap-3 mb-4">
          <ShieldAlert size={24} className="text-n-red flex-shrink-0 mt-0.5" />
          <div>
            <h3 className="text-n-red font-semibold mb-2">Confirmation Required</h3>
            <p className="text-n-text text-sm whitespace-pre-wrap">{message}</p>
          </div>
        </div>
        <div className="flex gap-3 justify-end">
          <button
            onClick={onReject}
            className="px-4 py-2 rounded-lg border border-n-border text-n-muted hover:text-n-text hover:border-n-text transition-colors text-sm"
          >
            Cancel
          </button>
          <button
            onClick={onApprove}
            className="px-4 py-2 rounded-lg bg-n-red/20 border border-n-red text-n-red hover:bg-n-red/30 transition-colors text-sm font-semibold"
          >
            Proceed Anyway
          </button>
        </div>
      </div>
    </div>
  )
}

// ── ChatPanel ─────────────────────────────────────────────────────────────────
// `confirmation` prop: string message (when non-null, shows the modal)
// `sendConfirm(bool)` is called by the modal buttons AND clears the modal in parent
export default function ChatPanel({ messages, isThinking, isConnected, sendMessage, sendConfirm, confirmation }) {
  const [input, setInput] = useState('')
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)

  // Auto-scroll to bottom whenever messages update
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = useCallback(() => {
    const text = input.trim()
    if (!text || !isConnected || isThinking) return
    sendMessage(text)
    setInput('')
    textareaRef.current?.focus()
  }, [input, isConnected, isThinking, sendMessage])

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && e.ctrlKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* ── Messages ──────────────────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto px-4 pt-4 pb-2">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-n-muted text-center space-y-3">
            <Cpu size={48} className="text-n-accent/40" />
            <p className="text-lg text-n-text/60">NeuronOS ready</p>
            <p className="text-xs max-w-xs">
              Talk to your AI OS in natural language. It can run commands,
              manage files, browse the web, and control the desktop.
            </p>
          </div>
        ) : (
          messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* ── Input area ─────────────────────────────────────────────────────── */}
      <div className="border-t border-n-border p-3">
        <div className="flex gap-2 items-end">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              isConnected
                ? 'Type a message… (Ctrl+Enter to send)'
                : 'Connecting to NeuronOS backend…'
            }
            disabled={!isConnected || isThinking}
            rows={3}
            className="flex-1 bg-n-surface border border-n-border rounded-lg px-3 py-2 text-sm text-n-text
                       placeholder-n-muted resize-none focus:outline-none focus:border-n-accent/50
                       disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || !isConnected || isThinking}
            className="p-2.5 rounded-lg bg-n-accent/10 border border-n-accent/30 text-n-accent
                       hover:bg-n-accent/20 disabled:opacity-30 disabled:cursor-not-allowed
                       transition-colors flex-shrink-0"
            title="Send (Ctrl+Enter)"
          >
            {isThinking ? (
              <Loader2 size={18} className="animate-spin" />
            ) : (
              <Send size={18} />
            )}
          </button>
        </div>
        <div className="mt-1.5 text-[10px] text-n-muted flex gap-4">
          <span>Ctrl+Enter — send</span>
          <span className={isConnected ? 'text-n-green' : 'text-n-red'}>
            {isConnected ? '● connected' : '○ disconnected'}
          </span>
        </div>
      </div>

      {/* ── Confirmation modal (controlled by parent via `confirmation` prop) ─ */}
      {confirmation && (
        <ConfirmationModal
          message={confirmation}
          onApprove={() => sendConfirm(true)}
          onReject={() => sendConfirm(false)}
        />
      )}
    </div>
  )
}
