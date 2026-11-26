import type { OfferAllocation, OfferInput } from './api'

export interface DraftOffer extends OfferAllocation {
  pinnedShare: number | null
}

export function startDraft(offers: readonly OfferAllocation[]): DraftOffer[] {
  return offers.map((offer) => ({
    ...offer,
    pinnedShare: offer.pinned && offer.state === 'active' ? offer.share : null,
  }))
}

export function requestedOffers(draft: readonly DraftOffer[]): OfferInput[] {
  return draft.filter(({ state }) => state === 'active').map(({ offer_id, pinnedShare }) => ({
    offer_id,
    pinned_share: pinnedShare,
  }))
}

export function validShare(share: number) {
  return Number.isInteger(share) && share >= 0 && share <= 100
}

export function allocateShares(offers: readonly OfferInput[]): { shares: Map<number, number>; error: string } {
  const shares = new Map<number, number>()
  const automatic: number[] = []
  let pinnedTotal = 0

  for (const { offer_id, pinned_share } of offers) {
    if (pinned_share === null) {
      automatic.push(offer_id)
      continue
    }
    if (!validShare(pinned_share)) return { shares, error: 'Введите целую долю от 0 до 100%' }
    shares.set(offer_id, pinned_share)
    pinnedTotal += pinned_share
  }

  if (pinnedTotal > 100) return { shares, error: 'Сумма фиксированных долей превышает 100%' }
  if (!automatic.length) {
    const error = offers.length && pinnedTotal !== 100 ? 'Фиксированные доли должны в сумме дать 100%' : ''
    return { shares, error }
  }

  const remaining = 100 - pinnedTotal
  const base = Math.floor(remaining / automatic.length)
  const extra = remaining % automatic.length
  automatic.forEach((id, index) => shares.set(id, base + (index < extra ? 1 : 0)))
  return { shares, error: '' }
}
