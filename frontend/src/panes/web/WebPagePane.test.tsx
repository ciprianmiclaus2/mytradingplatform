import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { Pane } from '../../dashboard/types'
import { mockApi, type MockRequest } from '../../test/mockApi'
import { renderPane } from '../../test/renderPane'
import { WebPagePane } from './WebPagePane'

const BLOCKED = 'https://blocked.example/'
const embedCheck = (req: MockRequest) => {
  const url = req.query.get('url')!
  return url === BLOCKED
    ? { url, embeddable: false, reason: "The site only allows being embedded by: 'self'" }
    : { url, embeddable: true, reason: null }
}

const frame = () => screen.getByTitle(/^Web page:/) as HTMLIFrameElement

describe('WebPagePane', () => {
  it('shows the page in a sandboxed frame and reloads it on refresh', async () => {
    const api = mockApi({ 'GET /web/embed-check': embedCheck })
    renderPane(WebPagePane, { type: 'web', config: { url: 'https://example.com/chart' } })
    const first = frame()
    expect(first).toHaveAttribute('src', 'https://example.com/chart')
    expect(first.getAttribute('sandbox')).toContain('allow-scripts')
    expect(first.getAttribute('sandbox')).not.toContain('allow-top-navigation')
    expect(screen.getByText('Loading…')).toBeInTheDocument()
    fireEvent.load(first)
    expect(screen.queryByText('Loading…')).not.toBeInTheDocument()
    await waitFor(() => expect(api.find('GET', '/web/embed-check')).toHaveLength(1))
    expect(api.find('GET', '/web/embed-check')[0].query.get('origin')).toBe(window.location.origin)

    await userEvent.click(screen.getByRole('button', { name: 'Refresh page' }))
    expect(frame()).not.toBe(first) // a new frame: the page loads again
    await waitFor(() => expect(api.find('GET', '/web/embed-check')).toHaveLength(2))
    expect(screen.getByRole('link', { name: 'Open in new window' })).toHaveAttribute('target', '_blank')
  })

  it('explains a blocked site, links to it, and can try anyway', async () => {
    mockApi({ 'GET /web/embed-check': embedCheck })
    renderPane(WebPagePane, { type: 'web', config: { url: BLOCKED } })
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('blocked.example does not allow being shown inside other apps')
    expect(alert).toHaveTextContent("'self'")
    expect(within(alert).getByRole('link', { name: 'Open in new window' })).toHaveAttribute('href', BLOCKED)
    await userEvent.click(within(alert).getByRole('button', { name: 'Try showing it here anyway' }))
    expect(frame()).toHaveAttribute('src', BLOCKED)
  })

  it('still shows the page when the check fails', async () => {
    const api = mockApi({})
    renderPane(WebPagePane, { type: 'web', config: { url: 'https://example.com/' } })
    await waitFor(() => expect(api.find('GET', '/web/embed-check')).toHaveLength(1))
    expect(frame()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('changes the address, warning first about a blocked site', async () => {
    mockApi({ 'GET /web/embed-check': embedCheck })
    const { lastConfig } = renderPane(WebPagePane, { type: 'web', config: { url: 'https://example.com/', other: 1 } })
    await userEvent.click(screen.getByRole('button', { name: 'Change web address' }))
    const dialog = screen.getByRole('dialog', { name: 'Change web address' })
    const input = within(dialog).getByLabelText('Web address')
    await userEvent.clear(input)
    await userEvent.type(input, 'not a url{Enter}')
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Enter a web address')

    await userEvent.clear(input)
    await userEvent.type(input, 'blocked.example{Enter}')
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('does not allow being shown inside other apps')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save anyway' }))
    expect(lastConfig()).toEqual({ url: BLOCKED, other: 1 })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('asks for an address when none is saved', async () => {
    mockApi({ 'GET /web/embed-check': embedCheck })
    const { lastConfig } = renderPane(WebPagePane, { type: 'web', config: { url: 'javascript:alert(1)' } })
    expect(screen.queryByTitle(/^Web page:/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Set web address…' }))
    await userEvent.type(screen.getByLabelText('Web address'), 'example.org{Enter}')
    await waitFor(() => expect(lastConfig()).toEqual({ url: 'https://example.org/' }))
    expect(frame()).toHaveAttribute('src', 'https://example.org/')
  })

  it('asks the dashboard to close the pane', async () => {
    mockApi({ 'GET /web/embed-check': embedCheck })
    const onRemove = vi.fn()
    const pane: Pane = { id: 'p', type: 'web', title: 'Web page', config: { url: 'https://example.com/' } }
    render(<WebPagePane pane={pane} onConfigChange={() => {}} onRemove={onRemove} />)
    await userEvent.click(screen.getByRole('button', { name: 'Close web page' }))
    expect(onRemove).toHaveBeenCalledOnce()
  })
})
