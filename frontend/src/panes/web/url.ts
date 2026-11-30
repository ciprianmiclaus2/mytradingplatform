import type { Pane } from '../../dashboard/types'
import { readString } from '../config'

/**
 * Turn typed text into a web address: adds https:// when no scheme is given.
 * Returns null unless the result is an http(s) address with a host.
 */
export function normaliseWebUrl(text: string): string | null {
  const trimmed = text.trim()
  if (!trimmed || /\s/.test(trimmed)) return null
  const withScheme = /^[a-z][a-z0-9+.-]*:/i.test(trimmed) ? trimmed : `https://${trimmed}`
  try {
    const url = new URL(withScheme)
    if ((url.protocol !== 'http:' && url.protocol !== 'https:') || !url.hostname) return null
    return url.href
  } catch {
    return null
  }
}

/** The pane's saved page address, if valid. */
export function webPaneUrl(pane: Pane): string | null {
  const saved = readString(pane.config, 'url')
  return saved ? normaliseWebUrl(saved) : null
}

/** Tab label: the site's host name, without "www.". */
export function webPageLabel(pane: Pane): string | undefined {
  const url = webPaneUrl(pane)
  return url ? new URL(url).hostname.replace(/^www\./, '') : undefined
}
