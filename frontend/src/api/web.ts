import type { EmbedCheck } from '../types/api'
import { apiRequest } from './client'

/** Ask the backend whether `url` allows being shown in a frame on this page's origin. */
export function checkEmbed(url: string, signal?: AbortSignal): Promise<EmbedCheck> {
  const query = new URLSearchParams({ url, origin: window.location.origin })
  return apiRequest<EmbedCheck>(`/web/embed-check?${query}`, { signal })
}
