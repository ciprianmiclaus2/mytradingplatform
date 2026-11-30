import { useState, type FormEvent } from 'react'
import { checkEmbed } from '../../api/web'
import { buttonClass, DialogButtons, FormError, inputClass, Modal, primaryButtonClass } from '../../components/Modal'
import type { EmbedCheck } from '../../types/api'
import type { PaneSetupProps } from '../types'
import { normaliseWebUrl } from './url'

interface Props {
  title: string
  submitLabel: string
  initialUrl?: string
  onSubmit: (url: string) => void
  onCancel: () => void
}

/**
 * Asks for a page address, then checks with the backend whether the site lets
 * the app show it. A site that blocks embedding gets a warning; it can still be used.
 */
export function WebPageDialog({ title, submitLabel, initialUrl = '', onSubmit, onCancel }: Props) {
  const [text, setText] = useState(initialUrl)
  const [error, setError] = useState<string | null>(null)
  const [checking, setChecking] = useState(false)
  const [blocked, setBlocked] = useState<{ url: string; check: EmbedCheck } | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const url = normaliseWebUrl(text)
    if (!url) {
      setError('Enter a web address, e.g. https://www.tradingview.com/chart/ or example.com')
      return
    }
    setError(null)
    setChecking(true)
    let check: EmbedCheck | null = null
    try {
      check = await checkEmbed(url)
    } catch {
      check = null // The check is advisory: if it cannot run, just use the page.
    } finally {
      setChecking(false)
    }
    if (check?.embeddable === false) setBlocked({ url, check })
    else onSubmit(url)
  }

  return (
    <Modal title={title} onClose={onCancel}>
      {blocked ? (
        <div>
          <p role="alert" className="rounded bg-amber-50 px-2 py-1.5 text-sm text-amber-800">
            <strong>{new URL(blocked.url).hostname}</strong> does not allow being shown inside other apps, so the pane will
            show an “Open in new window” button instead of the page.
            {blocked.check.reason && <span className="mt-1 block text-xs text-amber-700">{blocked.check.reason}</span>}
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <button type="button" onClick={() => setBlocked(null)} className={buttonClass}>
              Change address
            </button>
            <button type="button" onClick={() => onSubmit(blocked.url)} className={primaryButtonClass}>
              {submitLabel} anyway
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit} noValidate>
          <label className="block text-sm text-slate-700">
            Web address
            <input
              type="url"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="https://…"
              className={`${inputClass} mt-1`}
              aria-invalid={error !== null}
            />
          </label>
          <p className="mt-2 text-xs text-slate-500">
            The page is reloaded each time the app opens. Some sites (e.g. Yahoo Finance, Google, most news sites) refuse to be
            shown inside other apps; you will be told if that is the case.
          </p>
          <FormError message={error} />
          {checking ? (
            <p role="status" className="mt-5 text-right text-sm text-slate-500">
              Checking the site…
            </p>
          ) : (
            <DialogButtons onCancel={onCancel} submitLabel={submitLabel} />
          )}
        </form>
      )}
    </Modal>
  )
}

/** "Add pane → Web page": ask for the address before the pane is added. */
export function WebPageSetup({ onCreate, onCancel }: PaneSetupProps) {
  return <WebPageDialog title="Add web page" submitLabel="Add" onSubmit={(url) => onCreate({ url })} onCancel={onCancel} />
}
