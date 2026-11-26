export interface CatalogItem {
  id: number
  name: string
}

export interface Catalog {
  campaigns: CatalogItem[]
  domains: CatalogItem[]
  groups: CatalogItem[]
  sources: CatalogItem[]
  offers: CatalogItem[]
}

export interface CampaignInput {
  name: string
  country_code: string
  offer_id: number
  domain_id: number
  group_id: number
  traffic_source_id: number
}

export interface CampaignSummary extends CatalogItem {
  alias: string
}

export interface OfferAllocation {
  offer_id: number
  name: string
  share: number
  state: string
  pinned: boolean
}

export interface Stream {
  id: number
  name: string
  schema: string
  position: number
  offers: OfferAllocation[]
  editable: boolean
  revision: string
}

export interface Campaign extends CampaignSummary {
  streams: Stream[]
  admin_url?: string | null
}

export interface OfferInput {
  offer_id: number
  pinned_share: number | null
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

function errorDetail(body: unknown): string | null {
  if (typeof body !== 'object' || body === null || !('detail' in body)) return null

  const { detail } = body
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return 'Проверьте заполнение полей и повторите запрос'
  if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') {
    return detail.message
  }
  return null
}

async function request<Result>(path: string, options: RequestInit = {}): Promise<Result> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...options, headers })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Сервер недоступен. Проверьте подключение и повторите запрос')
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(response.status, errorDetail(body) ?? `Сервер вернул ошибку ${response.status}`)
  }
  if (body === null) throw new Error('Сервер вернул пустой ответ')
  return body as Result
}

export function getCatalog(signal?: AbortSignal) {
  return request<Catalog>('/catalog', { signal })
}

export function createCampaign(input: CampaignInput, idempotencyKey: string) {
  return request<CampaignSummary>('/campaigns', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(input),
  })
}

export function getCampaign(id: number, signal?: AbortSignal) {
  return request<Campaign>(`/campaigns/${id}`, { signal })
}

export function updateOffers(campaignId: number, streamId: number, offers: OfferInput[], revision: string) {
  return request<Campaign>(`/campaigns/${campaignId}/streams/${streamId}/offers`, {
    method: 'PUT',
    body: JSON.stringify({ offers, revision }),
  })
}

export function describeError(error: unknown): string {
  return error instanceof Error ? error.message : 'Не удалось выполнить запрос'
}
