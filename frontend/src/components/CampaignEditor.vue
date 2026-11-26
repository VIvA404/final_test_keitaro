<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { describeError, getCampaign } from '../api'
import type { Campaign, Catalog } from '../api'
import CatalogSelect from './CatalogSelect.vue'
import StreamOffers from './StreamOffers.vue'

const { catalog, catalogLoading } = defineProps<{ catalog: Catalog | null; catalogLoading: boolean }>()
const campaignId = defineModel<number | null>('campaignId', { required: true })
const campaign = shallowRef<Campaign | null>(null)
const streamId = shallowRef<number | null>(null)
const loading = shallowRef(false)
const loadError = shallowRef('')
const lockSelection = shallowRef(false)
const retry = shallowRef(0)

const streams = computed(() => [...(campaign.value?.streams ?? [])].sort((a, b) => a.position - b.position))
const stream = computed(() => streams.value.find(({ id }) => id === streamId.value))
const adminUrl = computed(() => {
  if (!campaign.value?.admin_url) return null
  try {
    const url = new URL(campaign.value.admin_url)
    return ['https:', 'http:'].includes(url.protocol) ? url.href : null
  } catch {
    return null
  }
})

watch([campaignId, retry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  campaign.value = null
  streamId.value = null
  loadError.value = ''
  lockSelection.value = false
  loading.value = id !== null
  if (id === null) return

  try {
    const data = await getCampaign(id, controller.signal)
    if (controller.signal.aborted) return
    campaign.value = data
    streamId.value = streams.value.find(({ editable }) => editable)?.id ?? streams.value[0]?.id ?? null
  } catch (cause) {
    if (!controller.signal.aborted) loadError.value = describeError(cause)
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

function acceptCampaign(data: Campaign) {
  campaign.value = data
  if (!streams.value.some(({ id }) => id === streamId.value)) {
    lockSelection.value = false
    streamId.value = streams.value.find(({ editable }) => editable)?.id ?? streams.value[0]?.id ?? null
  } else if (!stream.value?.editable) {
    lockSelection.value = false
  }
}
</script>

<template>
  <div class="editor">
    <section class="panel campaign-selector" aria-labelledby="selector-title">
      <div class="selector-heading">
        <h2 id="selector-title" class="panel-title">Кампания и поток</h2>
        <a v-if="adminUrl" class="open-admin" :href="adminUrl" target="_blank" rel="noopener noreferrer">Открыть в Keitaro</a>
      </div>
      <div class="selector-fields">
        <CatalogSelect v-model="campaignId" label="Кампания" placeholder="Выберите кампанию" :options="catalog?.campaigns ?? []" :disabled="catalogLoading || lockSelection" />
        <CatalogSelect v-model="streamId" label="Поток" placeholder="Выберите поток" :options="streams" :disabled="loading || lockSelection" />
      </div>
      <p v-if="lockSelection" class="selector-hint muted">Опубликуйте или отмените изменения, чтобы выбрать другой поток</p>
    </section>

    <div v-if="loading" class="panel editor-message muted" role="status">Загружаем потоки кампании…</div>
    <div v-else-if="loadError" class="notice error" role="alert">
      <strong>Не удалось открыть кампанию</strong>
      <span>{{ loadError }}</span>
      <button type="button" class="button button-secondary retry" @click="retry++">Повторить загрузку</button>
    </div>
    <StreamOffers
      v-else-if="campaign && stream?.editable"
      :key="`${campaign.id}/${stream.id}`"
      :campaign-id="campaign.id"
      :stream="stream"
      :catalog-offers="catalog?.offers ?? []"
      @updated="acceptCampaign"
      @lock-selection="lockSelection = $event"
    />
    <div v-else-if="stream" class="panel editor-message">
      <h2 class="panel-title">{{ stream.name }}</h2>
      <p class="muted">У этого потока нет редактируемого списка офферов</p>
    </div>
    <div v-else-if="campaign" class="panel editor-message">
      <h2 class="panel-title">В кампании нет потоков</h2>
      <p class="muted">Создайте поток с офферами в Keitaro и повторите загрузку</p>
      <button type="button" class="button button-secondary retry" @click="retry++">Обновить потоки</button>
    </div>
    <div v-else class="panel editor-message">
      <h2 class="panel-title">Офферы потока</h2>
      <p class="muted">{{ catalog && !catalog.campaigns.length ? 'Кампаний пока нет. Создайте кампанию, чтобы настроить офферы.' : 'Выберите кампанию, чтобы увидеть её потоки.' }}</p>
    </div>
  </div>
</template>

<style scoped>
.editor { display: grid; gap: 16px; }
.campaign-selector, .editor-message { padding: 24px; }
.selector-heading { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px 16px; }
.open-admin { font-size: 13px; text-underline-offset: 3px; }
.open-admin:hover { color: var(--accent-hover); }
.selector-fields { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 16px; margin-top: 16px; }
.selector-hint { font-size: 13px; margin-top: 10px; }
.editor-message { display: grid; gap: 8px; font-size: 14px; }
.retry { justify-self: start; margin-top: 8px; }

@media (max-width: 550px) {
  .campaign-selector, .editor-message { padding: 16px; }
  .selector-fields { grid-template-columns: minmax(0, 1fr); }
}
</style>
