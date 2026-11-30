import { useEffect, useState } from 'react'
import { checkEmbed } from '../../api/web'
import type { EmbedCheck } from '../../types/api'
import { PaneToolbar } from '../common'
import type { PaneProps } from '../types'
import { WebPageDialog } from './WebPageDialog'
import { webPaneUrl } from './url'

const toolButton = 'rounded px-1.5 py-0.5 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900'

/**
 * Sandbox for the embedded page: it may run scripts, keep its own cookies and
 * logins, submit forms and open new windows, but cannot navigate the app itself.
 */
const SANDBOX = 'allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-downloads'

/** Shows a web page. It is loaded fresh whenever the pane is created (app start, refresh). */
export function WebPagePane({ pane, onConfigChange, onRemove }: PaneProps) {
  const url = webPaneUrl(pane)
  const [editing, setEditing] = useState(false)
  const [reloads, setReloads] = useState(0)
  const [loaded, setLoaded] = useState<string | null>(null)
  const [check, setCheck] = useState<{ key: string; result: EmbedCheck | null } | null>(null)
  const [showAnyway, setShowAnyway] = useState<string | null>(null)
  const frameKey = `${url}#${reloads}`

  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    checkEmbed(url, controller.signal)
      .then((result) => setCheck({ key: frameKey, result }))
      .catch(() => {
        if (!controller.signal.aborted) setCheck({ key: frameKey, result: null })
      })
    return () => controller.abort()
  }, [url, frameKey])

  const result = check?.key === frameKey ? check.result : null
  const blocked = result?.embeddable === false && showAnyway !== url

  const setUrl = (next: string) => {
    setEditing(false)
    onConfigChange({ ...pane.config, url: next })
  }

  return (
    <div className="flex h-full flex-col">
      <PaneToolbar>
        <span className="min-w-0 flex-1 truncate text-xs text-slate-500" title={url ?? undefined}>
          {url ?? 'No web address set'}
          {url && loaded !== frameKey && !blocked && <span className="ml-2 text-slate-400">Loading…</span>}
        </span>
        {url && (
          <>
            <button type="button" className={toolButton} onClick={() => setReloads((n) => n + 1)} aria-label="Refresh page" title="Refresh page">
              ↻
            </button>
            <a href={url} target="_blank" rel="noopener noreferrer" className={toolButton} aria-label="Open in new window" title="Open in new window">
              ↗
            </a>
          </>
        )}
        <button type="button" className={toolButton} onClick={() => setEditing(true)} aria-label="Change web address" title="Change web address">
          ✎
        </button>
        {onRemove && (
          <button
            type="button"
            className={`${toolButton} hover:bg-red-50 hover:text-red-600`}
            onClick={onRemove}
            aria-label="Close web page"
            title="Close"
          >
            ✕
          </button>
        )}
      </PaneToolbar>

      {!url ? (
        <div className="p-4 text-sm text-slate-600">
          <p>This pane has no web address yet.</p>
          <button type="button" onClick={() => setEditing(true)} className="mt-2 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50">
            Set web address…
          </button>
        </div>
      ) : blocked ? (
        <div role="alert" className="p-4 text-sm text-slate-700">
          <p>
            <strong>{new URL(url).hostname}</strong> does not allow being shown inside other apps.
          </p>
          {result?.reason && <p className="mt-1 text-xs text-slate-500">{result.reason}</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded bg-slate-800 px-3 py-1 text-white hover:bg-slate-900"
            >
              Open in new window
            </a>
            <button type="button" onClick={() => setShowAnyway(url)} className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50">
              Try showing it here anyway
            </button>
          </div>
        </div>
      ) : (
        <iframe
          key={frameKey}
          src={url}
          title={`Web page: ${new URL(url).hostname}`}
          sandbox={SANDBOX}
          referrerPolicy="strict-origin-when-cross-origin"
          onLoad={() => setLoaded(frameKey)}
          className="min-h-0 w-full flex-1 border-0 bg-white"
        />
      )}

      {editing && (
        <WebPageDialog
          title="Change web address"
          submitLabel="Save"
          initialUrl={url ?? ''}
          onSubmit={setUrl}
          onCancel={() => setEditing(false)}
        />
      )}
    </div>
  )
}
