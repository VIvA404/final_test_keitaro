<script setup lang="ts">
import { computed, reactive, shallowRef, watch } from 'vue'
import { createCampaign, describeError } from '../api'
import type { CampaignInput, CampaignSummary, Catalog, CatalogItem } from '../api'
import CatalogSelect from './CatalogSelect.vue'
import RouteDiagram from './RouteDiagram.vue'

const { catalog, loading } = defineProps<{ catalog: Catalog | null; loading: boolean }>()
const emit = defineEmits<{ created: [campaign: CampaignSummary]; openCampaign: [id: number] }>()

const form = reactive({
  name: '',
  countryCode: '',
  offerId: null as number | null,
  domainId: null as number | null,
  groupId: null as number | null,
  sourceId: null as number | null,
})
const pending = shallowRef(false)
const error = shallowRef('')
const created = shallowRef<CampaignSummary | null>(null)
const names = new Intl.DisplayNames('ru', { type: 'region', fallback: 'none' })
let previousRequest: { payload: string; key: string } | null = null

const countryCode = computed(() => form.countryCode.toUpperCase())
const countryName = computed(() => /^[A-Z]{2}$/.test(countryCode.value) ? names.of(countryCode.value) ?? '' : '')
const chosenOffer = computed(() => catalog?.offers.find(({ id }) => id === form.offerId))
const hasCatalogChoices = computed(() => Boolean(
  catalog?.offers.length && catalog.domains.length && catalog.groups.length && catalog.sources.length,
))

function keepChoice(options: CatalogItem[], current: number | null) {
  if (options.some(({ id }) => id === current)) return current
  return options.length === 1 ? options[0].id : null
}

watch(() => catalog, (updated) => {
  if (!updated) return
  form.domainId = keepChoice(updated.domains, form.domainId)
  form.groupId = keepChoice(updated.groups, form.groupId)
  form.sourceId = keepChoice(updated.sources, form.sourceId)
  if (!updated.offers.some(({ id }) => id === form.offerId)) form.offerId = null
}, { immediate: true })

async function submit() {
  const { name, offerId, domainId, groupId, sourceId } = form
  if (pending.value || !name || !countryCode.value || !offerId || !domainId || !groupId || !sourceId) return

  const input: CampaignInput = {
    name,
    country_code: countryCode.value,
    offer_id: offerId,
    domain_id: domainId,
    group_id: groupId,
    traffic_source_id: sourceId,
  }
  const payload = JSON.stringify(input)
  pending.value = true
  error.value = ''
  created.value = null
  try {
    if (previousRequest?.payload !== payload) {
      const random = crypto.getRandomValues(new Uint8Array(16))
      const key = Array.from(random, (byte) => byte.toString(16).padStart(2, '0')).join('')
      previousRequest = { payload, key }
    }
    const result = await createCampaign(input, previousRequest.key)
    created.value = result
    form.name = ''
    previousRequest = null
    emit('created', result)
  } catch (cause) {
    error.value = describeError(cause)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <div class="create-layout">
    <section class="panel form-panel" aria-labelledby="settings-heading">
      <form :aria-busy="pending" @submit.prevent="submit">
        <div class="form-content">
          <h2 id="settings-heading" class="panel-title">Параметры кампании</h2>
          <fieldset class="form-fields" :disabled="pending">
            <legend class="sr-only">Кампания и маршрутизация</legend>
            <label class="field campaign-name">
              <span class="field-label">Название</span>
              <input v-model.trim="form.name" class="field-control" name="name" placeholder="Например, Поиск DE" maxlength="160" required />
            </label>
            <div class="field">
              <label for="campaign-country" class="field-label">Гео-код страны</label>
              <input id="campaign-country" v-model.trim="form.countryCode" class="field-control country-input" name="country_code" placeholder="DE" maxlength="2" pattern="[A-Za-z]{2}" autocomplete="off" spellcheck="false" aria-describedby="country-hint" required />
              <span id="country-hint" class="field-hint">Две латинские буквы по ISO</span>
            </div>
            <CatalogSelect v-model="form.offerId" label="Оффер" placeholder="Выберите оффер" :options="catalog?.offers ?? []" required />
          </fieldset>
        </div>

        <div class="form-content tracker-settings">
          <h3 class="settings-title">Настройки Keitaro</h3>
          <fieldset class="form-fields tracker-fields" :disabled="pending">
            <legend class="sr-only">Настройки Keitaro</legend>
            <CatalogSelect v-model="form.domainId" label="Домен" placeholder="Выберите домен" :options="catalog?.domains ?? []" :show-id="false" required />
            <CatalogSelect v-model="form.groupId" label="Группа" placeholder="Выберите группу" :options="catalog?.groups ?? []" :show-id="false" required />
            <CatalogSelect v-model="form.sourceId" label="Источник трафика" placeholder="Выберите источник" :options="catalog?.sources ?? []" :show-id="false" required />
          </fieldset>
        </div>

        <div class="form-footer">
          <p v-if="catalog && !hasCatalogChoices" class="muted availability">Для создания нужны домен, группа, источник и оффер в Keitaro</p>
          <div v-if="error" class="notice error" role="alert">{{ error }}</div>
          <div v-if="created" class="notice success creation-result" role="status">
            <div><strong>{{ created.name }}</strong><br />Кампания создана <span class="identifier">(#{{ created.id }})</span></div>
            <button type="button" class="button button-plain" @click="emit('openCampaign', created.id)">Открыть в редакторе</button>
          </div>
          <button class="button button-primary create-button" type="submit" :disabled="pending || loading || !hasCatalogChoices">
            {{ pending ? 'Создание…' : 'Создать кампанию' }}
          </button>
        </div>
      </form>
    </section>

    <RouteDiagram
      :country-code="countryCode.length === 2 ? countryCode : ''"
      :country-name="countryName"
      :offer-name="chosenOffer?.name ?? ''"
      :offer-id="form.offerId"
    />
  </div>
</template>

<style scoped>
.create-layout { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(290px, 1fr); gap: 20px; align-items: start; }
.form-content { padding: 24px; }
.form-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; min-inline-size: 0; padding: 0; margin: 20px 0 0; border: 0; }
.campaign-name { grid-column: 1 / -1; }
.country-input { text-transform: uppercase; }
.tracker-settings { border-top: 1px solid var(--line); }
.settings-title { font-size: 15px; line-height: 1.25; font-weight: 600; }
.tracker-fields { grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 16px; }
.form-footer { display: grid; gap: 12px; padding: 16px 24px; border-top: 1px solid var(--line); }
.create-button { justify-self: start; }
.creation-result { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; }
.availability { font-size: 13px; }

@media (max-width: 1120px) {
  .create-layout { grid-template-columns: minmax(0, 1.35fr) minmax(250px, 1fr); }
  .tracker-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 950px) {
  .create-layout { grid-template-columns: minmax(0, 1fr); }
  .tracker-fields { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

@media (max-width: 510px) {
  .form-content { padding: 20px 16px; }
  .form-footer { padding-inline: 16px; }
  .form-fields { grid-template-columns: minmax(0, 1fr); }
  .create-button { width: 100%; }
}
</style>
