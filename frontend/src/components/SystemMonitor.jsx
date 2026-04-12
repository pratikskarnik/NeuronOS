/**
 * SystemMonitor — live CPU / RAM / Disk stats + top processes.
 *
 * Polls GET /system/stats every 3 seconds.
 * Displays animated bars for resource usage and a mini process list.
 */
import { useEffect, useState } from 'react'
import { Activity, HardDrive, MemoryStick, Cpu } from 'lucide-react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function StatBar({ label, percent, icon: Icon, color }) {
  return (
    <div className="mb-2">
      <div className="flex items-center justify-between text-[10px] mb-1">
        <span className="flex items-center gap-1 text-n-muted">
          <Icon size={10} />
          {label}
        </span>
        <span className={`font-semibold ${color}`}>{percent?.toFixed(1)}%</span>
      </div>
      <div className="h-1.5 bg-n-border rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${
            percent > 85 ? 'bg-n-red' : percent > 60 ? 'bg-n-yellow' : 'bg-n-green'
          }`}
          style={{ width: `${Math.min(percent || 0, 100)}%` }}
        />
      </div>
    </div>
  )
}

export default function SystemMonitor() {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false

    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE}/system/stats`)
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = await res.json()
        if (!cancelled) {
          setStats(data)
          setError(null)
        }
      } catch (e) {
        if (!cancelled) setError('Backend offline')
      }
    }

    poll()
    const interval = setInterval(poll, 3000)
    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [])

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-3 py-2 border-b border-n-border flex-shrink-0">
        <span className="text-xs font-semibold text-n-muted uppercase tracking-wider flex items-center gap-1">
          <Activity size={11} />
          System
        </span>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-2">
        {error ? (
          <p className="text-n-red text-[10px] italic">{error}</p>
        ) : !stats ? (
          <p className="text-n-muted text-[10px] italic">Loading…</p>
        ) : (
          <>
            {/* Resource bars */}
            <StatBar label="CPU" percent={stats.cpu_percent} icon={Cpu} color="text-n-cyan" />
            <StatBar label="RAM" percent={stats.memory_percent} icon={MemoryStick} color="text-n-blue" />
            <StatBar label="Disk" percent={stats.disk_percent} icon={HardDrive} color="text-n-purple" />

            {/* Numeric detail */}
            <div className="text-[10px] text-n-muted mb-3 space-y-0.5">
              <div>RAM: {stats.memory_used_gb}GB / {stats.memory_total_gb}GB</div>
              <div>Disk: {stats.disk_used_gb}GB / {stats.disk_total_gb}GB</div>
              <div>Uptime: {Math.floor(stats.uptime_seconds / 3600)}h {Math.floor((stats.uptime_seconds % 3600) / 60)}m</div>
            </div>

            {/* Top processes */}
            {stats.processes?.length > 0 && (
              <>
                <div className="text-[10px] text-n-muted uppercase tracking-wider mb-1">Top Processes</div>
                <div className="space-y-0.5">
                  {stats.processes.map((p, i) => (
                    <div key={i} className="flex items-center justify-between text-[10px]">
                      <span className="truncate text-n-text flex-1 mr-2">{p.name}</span>
                      <span className="text-n-cyan flex-shrink-0 w-12 text-right">
                        {(p.cpu_percent || 0).toFixed(1)}%
                      </span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}
