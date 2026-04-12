/**
 * StatusBar — bottom-of-header info strip.
 *
 * Displays:
 *  - Active tool name (when the agent is calling a tool)
 *  - WebSocket connection status
 *  - Memory status (task count from SQLite)
 *  - Current time
 */
import { useEffect, useState } from 'react'
import { Brain, Circle, Wifi, WifiOff, Clock } from 'lucide-react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function StatusBar({ isConnected, isThinking, activeTool, memoryCount }) {
  const [time, setTime] = useState('')

  useEffect(() => {
    const tick = () => {
      const now = new Date()
      setTime(
        now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
      )
    }
    tick()
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="flex items-center gap-4 px-4 py-1.5 border-t border-n-border bg-n-surface/80 text-[11px] text-n-muted flex-shrink-0">
      {/* Connection */}
      <span className={`flex items-center gap-1.5 ${isConnected ? 'text-n-green' : 'text-n-red'}`}>
        {isConnected ? <Wifi size={11} /> : <WifiOff size={11} />}
        {isConnected ? 'connected' : 'disconnected'}
      </span>

      {/* Active tool */}
      {activeTool && (
        <span className="flex items-center gap-1.5 text-n-yellow">
          <Circle size={7} className="animate-pulse fill-n-yellow" />
          {activeTool}
        </span>
      )}

      {/* Thinking indicator */}
      {isThinking && !activeTool && (
        <span className="flex items-center gap-1.5 text-n-purple">
          <Circle size={7} className="animate-pulse fill-n-purple" />
          thinking…
        </span>
      )}

      {/* Spacer */}
      <span className="flex-1" />

      {/* Memory */}
      {memoryCount != null && (
        <span className="flex items-center gap-1.5">
          <Brain size={11} className="text-n-purple" />
          {memoryCount} memories
        </span>
      )}

      {/* Clock */}
      <span className="flex items-center gap-1.5 tabular-nums">
        <Clock size={11} />
        {time}
      </span>
    </div>
  )
}
