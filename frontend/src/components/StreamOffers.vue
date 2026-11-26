<script setup lang="ts">
import { computed, nextTick, shallowRef, useTemplateRef, watch } from 'vue'
import { ApiError, describeError, getCampaign, updateOffers } from '../api'
import type { Campaign, CatalogItem, Stream } from '../api'
import { allocateShares, requestedOffers, startDraft, validShare } from '../offerDraft'
import type { DraftOffer } from '../offerDraft'
import CatalogSelect from './CatalogSelect.vue'

const { campaignId, stream, catalogOffers } = defineProps<{
  campaignId: number
  stream: Stream
  catalogOffers: CatalogItem[]
}>()
const emit = defineEmits<{ updated: [campaign: Campaign]; lockSelection: [locked: boolean] }>()

const draft = shallowRef<DraftOffer[]>([])
const search = shallowRef('')
const chosenOfferId = shallowRef<number | null>(null)
const busy = shallowRef(false)
const error = shallowRef('')
const conflict = shallowRef(false)
const notice = shallowRef('')
const searchInput = useTemplateRef<HTMLInputElement>('searchInput')

const initial = computed(() => requestedOffers(startDraft(stream.offers)))
const proposed = computed(() => requestedOffers(draft.value))
const dirty = computed(() => {
  if (proposed.value.length !== initial.value.length) return true
  return proposed.value.some(({ offer_id, pinned_share }, index) => {
    const saved = initial.value[index]
    return offer_id !== saved.offer_id || pinned_share !== saved.pinned_share
  })
})
const allocation = computed(() => allocateShares(proposed.value))
const rows = computed(() => draft.value.map((offer) => {
  const share = dirty.value && offer.state === 'active'
    ? allocation.value.shares.get(offer.offer_id) ?? null
    : offer.share
  return { ...offer, displayShare: share }
}))
const shareTotal = computed(() => rows.value.reduce((sum, row) => (
  row.state === 'active' ? sum + (row.displayShare ?? 0) : sum
), 0))
const validation = computed(() => {
  if (!dirty.value) return ''
  if (proposed.value.length > 100) return 'В одном потоке может быть до 100 активных офферов'
  return allocation.value.error
})
const knownOffers = computed(() => new Set(catalogOffers.map(({ id }) => id)))
const availableOffers = computed(() => {
  const existing = new Set(draft.value.map(({ offer_id }) => offer_id))
  const query = search.value.toLocaleLowerCase('ru').replace(/^#/, '')
  return catalogOffers.filter(({ id, name }) => !existing.has(id) && (
    !query || name.toLocaleLowerCase('ru').includes(query) || String(id).includes(query)
  ))
})

function resetDraft() {
  draft.value = startDraft(stream.offers)
  search.value = ''
  chosenOfferId.value = null
}

watch(() => stream, () => {
  resetDraft()
  error.value = ''
  conflict.value = false
}, { immediate: true })
watch([dirty, busy], ([hasChanges, pending]) => emit('lockSelection', hasChanges || pending), { immediate: true })
watch(availableOffers, (options) => {
  if (options.some(({ id }) => id === chosenOfferId.value)) return
  chosenOfferId.value = search.value && options.length === 1 ? options[0].id : null
})

function clearFeedback() {
  notice.value = ''
  if (!conflict.value) error.value = ''
}

function addOffer(event: SubmitEvent) {
  const selected = availableOffers.value.find(({ id }) => id === chosenOfferId.value)
  if (!selected || busy.value) return

  clearFeedback()
  draft.value = [...draft.value, {
    offer_id: selected.id,
    name: selected.name,
    state: 'active',
    share: 0,
    pinned: false,
    pinnedShare: null,
  }]
  search.value = ''
  chosenOfferId.value = null
  if (document.activeElement === event.submitter) void nextTick(() => searchInput.value?.focus())
}

function editOffer(id: number, changes: Partial<DraftOffer>) {
  clearFeedback()
  draft.value = draft.value.map((offer) => offer.offer_id === id ? { ...offer, ...changes } : offer)
}

function restoreActionFocus(event: MouseEvent) {
  const button = event.currentTarget
  if (!(button instanceof HTMLButtonElement) || document.activeElement !== button) return
  const actions = button.parentElement
  void nextTick(() => {
    const nextButton = actions?.isConnected ? actions.querySelector('button') : null
    const target = nextButton ?? searchInput.value
    target?.focus()
  })
}

function removeOffer(id: number, event: MouseEvent) {
  if (stream.offers.some(({ offer_id }) => offer_id === id)) {
    editOffer(id, { state: 'removed', share: 0 })
  } else {
    clearFeedback()
    draft.value = draft.value.filter(({ offer_id }) => offer_id !== id)
  }
  restoreActionFocus(event)
}

function restoreOffer(id: number, event: MouseEvent) {
  const saved = stream.offers.find(({ offer_id }) => offer_id === id)
  editOffer(id, { state: 'active', share: saved?.state === 'active' ? saved.share : 0 })
  restoreActionFocus(event)
}

function togglePin(row: typeof rows.value[number], event: Event) {
  const { checked } = event.target as HTMLInputElement
  editOffer(row.offer_id, { pinnedShare: checked ? row.displayShare ?? 0 : null })
}

function changePin(id: number, event: Event) {
  editOffer(id, { pinnedShare: (event.target as HTMLInputElement).valueAsNumber })
}

function cancel() {
  resetDraft()
  clearFeedback()
  notice.value = 'Черновик сброшен'
}

async function publish() {
  if (!dirty.value || validation.value || conflict.value || busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''

  try {
    const result = await updateOffers(campaignId, stream.id, proposed.value, stream.revision)
    emit('updated', result)
    notice.value = 'Изменения опубликованы'
  } catch (cause) {
    conflict.value = cause instanceof ApiError && cause.status === 409
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}

async function reloadAndDiscard() {
  if (busy.value) return
  busy.value = true

  try {
    emit('updated', await getCampaign(campaignId))
    notice.value = 'Загружены изменения из Keitaro'
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="panel offer-panel" aria-labelledby="offer-title" :aria-busy="busy">
    <header class="offer-heading">
      <div class="offer-title-block">
        <h2 id="offer-title" class="panel-title">Офферы потока</h2>
        <p class="muted stream-name">{{ stream.name }} <span class="identifier">(#{{ stream.id }})</span></p>
      </div>
      <div class="offer-total">
        <span>Сумма долей</span>
        <strong v-if="!validation" class="identifier">{{ shareTotal }} %</strong>
        <strong v-else class="unavailable-total">Не рассчитана</strong>
      </div>
    </header>

    <p v-if="!rows.length" class="empty-offers muted">В этом потоке пока нет офферов</p>
    <template v-else>
      <div class="offer-grid offer-labels" aria-hidden="true">
        <span>Оффер</span><span>Доля</span><span>Фиксация</span><span></span>
      </div>
      <ul class="offers-list">
        <li v-for="row in rows" :key="row.offer_id" class="offer-grid offer-row" :class="{ 'offer-inactive': row.state !== 'active' }">
          <div class="offer-identity">
            <strong class="offer-name">{{ row.name }}</strong>
            <span class="muted identifier">#{{ row.offer_id }}</span>
            <span v-if="row.state === 'removed'" class="offer-state">Удалён</span>
            <span v-else-if="row.state !== 'active'" class="offer-state">Выключен</span>
          </div>

          <div class="offer-share">
            <label v-if="row.state === 'active' && row.pinnedShare !== null" class="pin-input">
              <span class="sr-only">Доля оффера {{ row.name }}</span>
              <input
                class="field-control"
                type="number"
                inputmode="numeric"
                min="0"
                max="100"
                step="1"
                :value="Number.isNaN(row.pinnedShare) ? '' : row.pinnedShare"
                :aria-invalid="!validShare(row.pinnedShare)"
                :disabled="busy"
                @input="changePin(row.offer_id, $event)"
              />
              <span aria-hidden="true">%</span>
            </label>
            <div v-else class="share-number">
              <span class="sr-only">Доля</span>
              <span class="identifier">{{ row.displayShare === null ? '…' : `${row.displayShare} %` }}</span>
              <span v-if="row.state === 'active' && row.displayShare !== null" class="share-track" aria-hidden="true">
                <span :style="{ width: `${row.displayShare}%` }"></span>
              </span>
            </div>
          </div>

          <label v-if="row.state === 'active'" class="pin-check">
            <input
              type="checkbox"
              :checked="row.pinnedShare !== null"
              :disabled="busy"
              :aria-label="`Фиксировать долю оффера ${row.name}`"
              @change="togglePin(row, $event)"
            />
            <span>Фиксировать</span>
          </label>
          <div v-else class="pin-check"></div>

          <div class="offer-action">
            <button v-if="row.state === 'active'" type="button" class="button button-plain button-danger" :aria-label="`Убрать оффер ${row.name}`" :disabled="busy" @click="removeOffer(row.offer_id, $event)">Убрать</button>
            <button v-else-if="row.state === 'removed' && knownOffers.has(row.offer_id)" type="button" class="button button-plain" :aria-label="`Вернуть оффер ${row.name}`" :disabled="busy" @click="restoreOffer(row.offer_id, $event)">Вернуть</button>
          </div>
        </li>
      </ul>
    </template>

    <form class="offer-add" @submit.prevent="addOffer">
      <label class="field">
        <span class="field-label">Поиск оффера</span>
        <input ref="searchInput" v-model.trim="search" class="field-control" type="search" placeholder="Название или ID" :disabled="busy || !catalogOffers.length" />
      </label>
      <CatalogSelect v-model="chosenOfferId" label="Результаты поиска" placeholder="Выберите оффер" :options="availableOffers" :disabled="busy" />
      <button type="submit" class="button button-secondary" :disabled="busy || chosenOfferId === null">Добавить</button>
    </form>

    <div class="offer-footer">
      <div v-if="validation" class="notice error" role="alert">{{ validation }}</div>
      <div v-if="error" class="notice error" role="alert">
        <strong>{{ conflict ? 'Изменения в Keitaro' : 'Не удалось опубликовать' }}</strong>
        <span>{{ error }}</span>
        <button v-if="conflict" type="button" class="button button-secondary discard" :disabled="busy" @click="reloadAndDiscard">{{ dirty ? 'Обновить и сбросить черновик' : 'Обновить из Keitaro' }}</button>
      </div>
      <div class="offer-footer-actions">
        <p class="muted save-status" :class="{ 'save-success': notice }" role="status">{{ notice || (dirty ? 'Есть неопубликованные изменения' : 'Все изменения опубликованы') }}</p>
        <button type="button" class="button button-secondary" :disabled="busy || !dirty" @click="cancel">Отменить</button>
        <button type="button" class="button button-primary" :disabled="busy || !dirty || Boolean(validation) || conflict" @click="publish">{{ busy ? 'Подождите…' : 'Опубликовать' }}</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.offer-heading { display: flex; justify-content: space-between; align-items: start; gap: 16px; padding: 24px; }
.offer-title-block { min-width: 0; }
.stream-name { margin-top: 4px; font-size: 13px; overflow-wrap: anywhere; }
.offer-total { flex: none; text-align: right; color: var(--muted); font-size: 12px; }
.offer-total strong { display: block; color: var(--accent); font-size: 24px; line-height: 1.16; font-weight: 560; letter-spacing: -.04em; }
.offer-total .unavailable-total { font-size: 14px; letter-spacing: normal; }
.empty-offers { padding: 12px 24px; border-top: 1px solid var(--line); font-size: 14px; }
.offer-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(78px, 110px) 126px 82px; align-items: center; gap: 16px; padding: 8px 24px; }
.offer-labels { color: var(--muted); background: var(--field); border-block: 1px solid var(--line); font-size: 12px; font-weight: 560; }
.offers-list { list-style: none; padding: 0; margin: 0; }
.offer-row { min-height: 64px; border-bottom: 1px solid var(--line); }
.offer-identity { display: flex; gap: 4px 8px; align-items: baseline; flex-wrap: wrap; min-width: 0; font-size: 12px; }
.offer-name { font-size: 14px; line-height: 1.3; font-weight: 560; overflow-wrap: anywhere; }
.offer-inactive { background: var(--field); }
.offer-state { color: var(--muted); font-size: 11px; }
.offer-share { min-width: 0; color: var(--ink); font-size: 14px; }
.share-number { display: grid; gap: 4px; }
.share-track { display: block; width: min(100%, 80px); height: 3px; border-radius: 2px; background: #ece5ea; }
.share-track span { display: block; height: 100%; border-radius: inherit; background: var(--accent); }
.pin-input, .pin-check { display: flex; align-items: center; gap: 6px; }
.pin-input .field-control { width: 76px; padding-inline: 6px; text-align: center; font-variant-numeric: tabular-nums; }
.pin-input .field-control[aria-invalid='true'] { border-color: var(--danger); }
.pin-check { color: var(--muted); font-size: 12px; }
.pin-check input { accent-color: var(--accent); cursor: pointer; width: 17px; height: 17px; margin: 0; }
.pin-check input:disabled { cursor: not-allowed; }
.offer-action { justify-self: end; }
.offer-add { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr) auto; align-items: end; gap: 12px; padding: 20px 24px; }
.offer-footer { display: grid; gap: 12px; padding: 16px 24px; border-top: 1px solid var(--line); }
.offer-footer-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.save-status { font-size: 13px; margin-right: auto; }
.save-success { color: #31523b; }
.discard { justify-self: start; margin-top: 4px; }

@media (max-width: 850px) {
  .offer-grid { gap: 8px; grid-template-columns: minmax(0, 1fr) minmax(72px, 98px) 104px 76px; }
}

@media (max-width: 550px) {
  .offer-heading, .empty-offers, .offer-grid, .offer-add, .offer-footer { padding-inline: 16px; }
  .offer-labels { display: none; }
  .offer-row { grid-template-columns: auto 1fr auto; gap: 6px 12px; border-top: 1px solid var(--line); border-bottom: 0; }
  .offer-row:last-child { border-bottom: 1px solid var(--line); }
  .offer-identity { grid-column: 1 / -1; }
  .offer-share { min-width: 68px; }
  .pin-input .field-control { width: 60px; }
  .offer-add { grid-template-columns: minmax(0, 1fr); }
  .save-status { width: 100%; }
}
</style>
