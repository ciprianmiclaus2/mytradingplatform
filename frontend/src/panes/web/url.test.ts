import { describe, expect, it } from 'vitest'
import { normaliseWebUrl, webPageLabel } from './url'

const pane = (config: Record<string, unknown>) => ({ id: 'p', type: 'web', title: 'Web page', config })

describe('web page addresses', () => {
  it('adds https:// and accepts only http(s) addresses with a host', () => {
    expect(normaliseWebUrl(' example.com/chart?x=1 ')).toBe('https://example.com/chart?x=1')
    expect(normaliseWebUrl('http://localhost:8080')).toBe('http://localhost:8080/')
    expect(normaliseWebUrl('HTTPS://Example.com')).toBe('https://example.com/')
    for (const bad of ['', '   ', 'javascript:alert(1)', 'ftp://example.com', 'data:text/html,hi', 'not a url', 'https://']) {
      expect(normaliseWebUrl(bad)).toBeNull()
    }
  })

  it('labels the tab with the host name', () => {
    expect(webPageLabel(pane({ url: 'https://www.tradingview.com/chart/' }))).toBe('tradingview.com')
    expect(webPageLabel(pane({ url: 'javascript:alert(1)' }))).toBeUndefined()
    expect(webPageLabel(pane({}))).toBeUndefined()
  })
})
