/**
 * FileExplorer — filesystem tree browser.
 *
 * - Fetches directory listings from GET /files?path=...
 * - Click a directory to expand/collapse (lazy loads children)
 * - Click a file to open it in a modal with syntax-highlighted content
 * - Shows file size and modification date
 * - Refresh button to reload the current root
 */
import hljs from 'highlight.js'
import {
  ChevronDown,
  ChevronRight,
  File,
  Folder,
  FolderOpen,
  RefreshCw,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function formatSize(bytes) {
  if (bytes == null) return ''
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}K`
  return `${(bytes / 1024 / 1024).toFixed(1)}M`
}

function formatDate(ts) {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleDateString()
}

function guessLang(filename) {
  const ext = filename.split('.').pop().toLowerCase()
  const map = {
    py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript',
    tsx: 'typescript', json: 'json', sh: 'bash', bash: 'bash',
    md: 'markdown', html: 'html', css: 'css', yaml: 'yaml', yml: 'yaml',
    toml: 'toml', rs: 'rust', go: 'go', java: 'java', cpp: 'cpp', c: 'c',
    txt: 'plaintext',
  }
  return map[ext] || 'plaintext'
}

// ── FileModal ─────────────────────────────────────────────────────────────────
function FileModal({ file, onClose }) {
  const [content, setContent] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch(`${API_BASE}/files/content?path=${encodeURIComponent(file.path)}`)
      .then((r) => r.json())
      .then((data) => data.content ?? '(empty)')
      .catch(() => '(Could not load file)')
      .then((text) => {
        setContent(text)
        setLoading(false)
      })
  }, [file.path])

  const highlighted = (() => {
    if (!content) return ''
    const lang = guessLang(file.name)
    try {
      return lang !== 'plaintext'
        ? hljs.highlight(content, { language: lang, ignoreIllegals: true }).value
        : hljs.highlightAuto(content).value
    } catch {
      return hljs.highlightAuto(content).value
    }
  })()

  return (
    <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-n-surface border border-n-border rounded-xl w-full max-w-3xl max-h-[80vh] flex flex-col shadow-2xl">
        <div className="flex items-center justify-between px-4 py-3 border-b border-n-border">
          <div className="flex items-center gap-2 text-sm">
            <File size={14} className="text-n-blue" />
            <span className="text-n-text font-semibold truncate">{file.name}</span>
            <span className="text-n-muted text-xs">{formatSize(file.size)}</span>
          </div>
          <button onClick={onClose} className="text-n-muted hover:text-n-text transition-colors">
            <X size={16} />
          </button>
        </div>
        <div className="flex-1 overflow-auto p-4">
          {loading ? (
            <p className="text-n-muted text-sm italic">Loading…</p>
          ) : (
            <pre className="hljs rounded-lg text-xs overflow-x-auto">
              <code dangerouslySetInnerHTML={{ __html: highlighted }} />
            </pre>
          )}
        </div>
      </div>
    </div>
  )
}

// ── TreeNode ──────────────────────────────────────────────────────────────────
function TreeNode({ entry, depth = 0 }) {
  const [open, setOpen] = useState(false)
  const [children, setChildren] = useState([])
  const [loading, setLoading] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)

  const isDir = entry.type === 'directory'
  const indent = depth * 12

  const toggle = useCallback(async () => {
    if (!isDir) {
      setSelectedFile(entry)
      return
    }
    if (open) {
      setOpen(false)
      return
    }
    setLoading(true)
    try {
      const res = await fetch(`${API_BASE}/files?path=${encodeURIComponent(entry.path)}`)
      const data = await res.json()
      setChildren(data.entries || [])
    } catch {
      setChildren([])
    } finally {
      setLoading(false)
      setOpen(true)
    }
  }, [isDir, open, entry])

  return (
    <>
      <div
        className="flex items-center gap-1.5 py-0.5 px-2 rounded hover:bg-n-border/40 cursor-pointer
                   text-xs text-n-text transition-colors select-none group"
        style={{ paddingLeft: `${8 + indent}px` }}
        onClick={toggle}
        title={entry.path}
      >
        {/* Expand arrow */}
        <span className="w-3 flex-shrink-0 text-n-muted">
          {isDir ? (open ? <ChevronDown size={10} /> : <ChevronRight size={10} />) : null}
        </span>

        {/* Icon */}
        {isDir ? (
          open ? <FolderOpen size={13} className="text-n-yellow flex-shrink-0" />
               : <Folder size={13} className="text-n-yellow flex-shrink-0" />
        ) : (
          <File size={13} className="text-n-blue flex-shrink-0" />
        )}

        {/* Name */}
        <span className="truncate flex-1">{entry.name}</span>

        {/* Meta */}
        <span className="text-n-muted text-[10px] opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
          {isDir ? '' : formatSize(entry.size)}
        </span>
      </div>

      {/* Loading indicator */}
      {loading && (
        <div className="text-n-muted text-[10px] italic pl-10">loading…</div>
      )}

      {/* Children */}
      {open && !loading && children.map((child, i) => (
        <TreeNode key={child.path || i} entry={child} depth={depth + 1} />
      ))}

      {/* File content modal */}
      {selectedFile && (
        <FileModal file={selectedFile} onClose={() => setSelectedFile(null)} />
      )}
    </>
  )
}

// ── FileExplorer ──────────────────────────────────────────────────────────────
export default function FileExplorer() {
  const [rootEntries, setRootEntries] = useState([])
  const [rootPath, setRootPath] = useState('~')
  const [loading, setLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetch(`${API_BASE}/files?path=${encodeURIComponent(rootPath)}`)
      const data = await res.json()
      setRootEntries(data.entries || [])
      if (data.path) setRootPath(data.path)
    } catch {
      setRootEntries([])
    } finally {
      setLoading(false)
    }
  }, [rootPath])

  useEffect(() => { load() }, []) // load on mount

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-n-border flex-shrink-0">
        <span className="text-xs font-semibold text-n-muted uppercase tracking-wider">Files</span>
        <button
          onClick={load}
          disabled={loading}
          className="text-n-muted hover:text-n-text transition-colors disabled:opacity-50"
          title="Refresh"
        >
          <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* Path breadcrumb */}
      <div className="px-3 py-1 text-[10px] text-n-muted truncate border-b border-n-border flex-shrink-0">
        {rootPath}
      </div>

      {/* Tree */}
      <div className="flex-1 overflow-y-auto py-1">
        {rootEntries.map((entry, i) => (
          <TreeNode key={entry.path || i} entry={entry} depth={0} />
        ))}
      </div>
    </div>
  )
}
