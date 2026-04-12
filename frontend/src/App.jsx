/**
 * App — root layout for NeuronOS.
 *
 * Layout (≥1280px):
 * ┌─────────────────────────────────────────────────────────────┐
 * │  TopBar: logo · active tool · connection badge              │
 * ├───────────────┬─────────────────────────────────────────────┤
 * │               │                                             │
 * │  FileExplorer │          ChatPanel                          │
 * │  (240px)      │                                             │
 * │               │                                             │
 * ├───────────────┤                                             │
 * │  SystemMonitor│                                             │
 * │               │                                             │
 * ├───────────────┴─────────────────────────────────────────────┤
 * │  TerminalPanel (collapsible, resizable)                     │
 * ├─────────────────────────────────────────────────────────────┤
 * │  StatusBar                                                  │
 * └─────────────────────────────────────────────────────────────┘
 */
import { useCallback, useEffect, useState } from 'react'
import { Brain, Cpu, Terminal, Zap } from 'lucide-react'

import ChatPanel from './components/ChatPanel'
import FileExplorer from './components/FileExplorer'
import StatusBar from './components/StatusBar'
import SystemMonitor from './components/SystemMonitor'
import TerminalPanel from './components/TerminalPanel'
import { useWebSocket } from './hooks/useWebSocket'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function App() {
  // ── Terminal lines state ────────────────────────────────────────────────────
  const [termLines, setTermLines] = useState([])
  const [activeTool, setActiveTool] = useState(null)
  const [memoryCount, setMemoryCount] = useState(null)
  const [confirmation, setConfirmation] = useState(null)

  // ── Terminal output callback (forwarded from WS hook) ───────────────────────
  const handleTerminalOutput = useCallback((text) => {
    const newLines = text.split('\n').filter((l) => l !== '')
    setTermLines((prev) => [...prev, ...newLines])
  }, [])

  // ── Confirmation callback ───────────────────────────────────────────────────
  const handleConfirmRequired = useCallback((message) => {
    setConfirmation(message)
  }, [])

  // ── WebSocket hook ──────────────────────────────────────────────────────────
  const { messages, isConnected, isThinking, sendMessage, sendConfirm } = useWebSocket({
    onTerminalOutput: handleTerminalOutput,
    onConfirmRequired: handleConfirmRequired,
  })

  // ── Track active tool from the latest message's running tool calls ──────────
  useEffect(() => {
    const lastMsg = messages[messages.length - 1]
    if (!lastMsg || lastMsg.role !== 'assistant') {
      setActiveTool(null)
      return
    }
    const running = lastMsg.toolCalls.find((tc) => tc.status === 'running')
    setActiveTool(running?.tool || null)
  }, [messages])

  // ── Load memory count ───────────────────────────────────────────────────────
  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(`${API_BASE}/memory/history?limit=1`)
        // We don't have a count endpoint — use the history response length as proxy
        // A proper implementation would add GET /memory/count
        if (res.ok) setMemoryCount('?')
      } catch {/* offline */ }
    }
    load()
  }, [])

  // ── Wrap sendConfirm to also clear the modal ────────────────────────────────
  const handleConfirm = useCallback((approved) => {
    setConfirmation(null)
    sendConfirm(approved)
  }, [sendConfirm])

  return (
    <div className="h-screen flex flex-col bg-n-bg overflow-hidden">
      {/* ── Top bar ──────────────────────────────────────────────────────────── */}
      <header className="flex items-center gap-4 px-4 py-2 border-b border-n-border bg-n-surface flex-shrink-0">
        {/* Logo */}
        <div className="flex items-center gap-2">
          <Brain size={20} className="text-n-accent" />
          <span className="text-n-accent font-bold tracking-widest text-sm">NEURON<span className="text-n-text">OS</span></span>
        </div>

        <div className="w-px h-4 bg-n-border" />

        {/* Active tool badge */}
        {activeTool ? (
          <div className="flex items-center gap-1.5 bg-n-yellow/10 border border-n-yellow/30 rounded px-2 py-0.5">
            <Zap size={11} className="text-n-yellow animate-pulse" />
            <span className="text-n-yellow text-xs font-mono">{activeTool}</span>
          </div>
        ) : isThinking ? (
          <div className="flex items-center gap-1.5 bg-n-purple/10 border border-n-purple/30 rounded px-2 py-0.5">
            <Cpu size={11} className="text-n-purple animate-spin" />
            <span className="text-n-purple text-xs">thinking</span>
          </div>
        ) : (
          <span className="text-xs text-n-muted">idle</span>
        )}

        <div className="flex-1" />

        {/* Connection */}
        <div className={`text-xs flex items-center gap-1.5 ${isConnected ? 'text-n-green' : 'text-n-red'}`}>
          <span className={`w-1.5 h-1.5 rounded-full ${isConnected ? 'bg-n-green animate-pulse' : 'bg-n-red'}`} />
          {isConnected ? 'online' : 'offline'}
        </div>
      </header>

      {/* ── Main content area ─────────────────────────────────────────────────── */}
      <div className="flex flex-1 min-h-0">
        {/* ── Left sidebar ──────────────────────────────────────────────────── */}
        <aside className="w-60 flex-shrink-0 border-r border-n-border flex flex-col">
          {/* File explorer takes ~60% of sidebar */}
          <div className="flex-1 min-h-0 overflow-hidden">
            <FileExplorer />
          </div>
          <div className="h-px bg-n-border" />
          {/* System monitor takes ~40% */}
          <div className="h-48 flex-shrink-0 overflow-hidden">
            <SystemMonitor />
          </div>
        </aside>

        {/* ── Chat panel ──────────────────────────────────────────────────────── */}
        <main className="flex-1 flex flex-col min-w-0 min-h-0">
          <div className="flex-1 min-h-0 overflow-hidden">
            <ChatPanel
              messages={messages}
              isThinking={isThinking}
              isConnected={isConnected}
              sendMessage={sendMessage}
              sendConfirm={handleConfirm}
              confirmation={confirmation}
            />
          </div>

          {/* Terminal panel at the bottom of the chat column */}
          <TerminalPanel
            lines={termLines}
            onClear={() => setTermLines([])}
          />
        </main>
      </div>

      {/* ── Status bar ───────────────────────────────────────────────────────── */}
      <StatusBar
        isConnected={isConnected}
        isThinking={isThinking}
        activeTool={activeTool}
        memoryCount={memoryCount}
      />
    </div>
  )
}
