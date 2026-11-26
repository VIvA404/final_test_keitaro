<script setup lang="ts">
import { nextTick, onMounted, onScopeDispose, shallowRef, useTemplateRef } from 'vue'
import { describeError, getCatalog } from './api'
import type { CampaignSummary, Catalog } from './api'
import CampaignCreator from './components/CampaignCreator.vue'
import CampaignEditor from './components/CampaignEditor.vue'

type View = 'create' | 'edit'

const view = shallowRef<View>('create')
const catalog = shallowRef<Catalog | null>(null)
const loading = shallowRef(false)
const catalogError = shallowRef('')
const selectedCampaignId = shallowRef<number | null>(null)
const heading = useTemplateRef<HTMLHeadingElement>('heading')
let catalogRequest: AbortController | null = null

async function reloadCatalog() {
  catalogRequest?.abort()
  const controller = new AbortController()
  catalogRequest = controller
  catalogError.value = ''
  loading.value = true
  try {
    const result = await getCatalog(controller.signal)
    if (!controller.signal.aborted) catalog.value = result
  } catch (error) {
    if (!controller.signal.aborted) catalogError.value = describeError(error)
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

async function navigate(next: View) {
  if (view.value === next) return
  view.value = next
  await nextTick()
  heading.value?.focus()
}

function registerCampaign(campaign: CampaignSummary) {
  if (!catalog.value || catalog.value.campaigns.some(({ id }) => id === campaign.id)) return
  catalog.value = { ...catalog.value, campaigns: [campaign, ...catalog.value.campaigns] }
}

function openCampaign(id: number) {
  selectedCampaignId.value = id
  void navigate('edit')
}

onMounted(reloadCatalog)
onScopeDispose(() => catalogRequest?.abort())
</script>

<template>
  <a class="skip-link" href="#workspace">К содержимому</a>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="product-name">
        <span class="product-mark" aria-hidden="true"><i></i><i></i><i></i></span>
        <div>Keitaro<span>Кампании</span></div>
      </div>

      <nav class="navigation" aria-label="Кампании">
        <button type="button" :aria-current="view === 'create' ? 'page' : undefined" @click="navigate('create')">
          <span class="nav-sign" aria-hidden="true">+</span>Создание
        </button>
        <button type="button" :aria-current="view === 'edit' ? 'page' : undefined" @click="navigate('edit')">
          <span class="nav-sign edit-sign" aria-hidden="true"></span>Редактор офферов
        </button>
      </nav>

      <div class="catalog-status" role="status">
        <span class="status-dot" :class="{ online: catalog && !catalogError, offline: catalogError }"></span>
        {{ loading ? 'Загрузка справочников' : catalogError ? 'Ошибка подключения' : catalog ? 'Справочники загружены' : 'Справочники не загружены' }}
      </div>
    </aside>

    <main id="workspace" class="workspace" tabindex="-1">
      <div class="workspace-content">
        <header class="page-header">
          <h1 ref="heading" tabindex="-1">{{ view === 'create' ? 'Новая кампания' : 'Редактор офферов' }}</h1>
          <button class="button button-secondary refresh" type="button" :disabled="loading" @click="reloadCatalog">
            {{ loading ? 'Обновление…' : 'Обновить справочники' }}
          </button>
        </header>

        <div v-if="catalogError" class="notice error" role="alert">
          <strong>Справочники недоступны</strong>
          <span>{{ catalogError }}</span>
        </div>

        <CampaignCreator
          v-show="view === 'create'"
          :catalog="catalog"
          :loading="loading"
          @created="registerCampaign"
          @open-campaign="openCampaign"
        />
        <CampaignEditor
          v-show="view === 'edit'"
          v-model:campaign-id="selectedCampaignId"
          :catalog="catalog"
          :catalog-loading="loading"
        />
      </div>
    </main>
  </div>
</template>

<style scoped>
.app-shell { display: grid; grid-template-columns: 224px minmax(0, 1fr); min-height: 100vh; }
.sidebar {
  display: flex;
  flex-direction: column;
  align-self: start;
  position: sticky;
  top: 0;
  min-height: 100vh;
  padding: 32px 16px 20px;
  border-right: 1px solid var(--line);
  background: var(--sidebar);
}
.product-name { display: flex; gap: 12px; align-items: center; margin: 0 8px 40px; font-size: 20px; font-weight: 620; line-height: 1.1; }
.product-name div > span { display: block; color: var(--muted); font-size: 12px; font-weight: 450; margin-top: 4px; }
.product-mark { position: relative; writing-mode: horizontal-tb; display: block; width: 36px; height: 36px; border-radius: 8px; background: var(--accent); flex: none; }
.product-mark::before { content: ''; position: absolute; inset: 11px 12px 11px 11px; border-left: 1px solid #ffd0c2; border-block: 1px solid #ffd0c2; }
.product-mark i { position: absolute; width: 5px; height: 5px; border-radius: 50%; background: #ffd0c2; top: 16px; left: 9px; }
.product-mark i:nth-child(2) { left: 22px; top: 9px; }
.product-mark i:nth-child(3) { left: 22px; top: 22px; }
.navigation { display: grid; gap: 4px; }
.navigation button {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 8px 10px;
  color: var(--muted);
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  text-align: left;
  font-size: 13px;
  font-weight: 540;
}
.navigation button:hover { background: var(--field); color: var(--ink); }
.navigation button[aria-current='page'] { background: var(--surface); color: var(--accent); border-color: var(--line); }
.nav-sign { display: inline-grid; place-items: center; width: 18px; height: 18px; flex: 0 0 18px; font-size: 22px; font-weight: 400; line-height: 1; }
.edit-sign::before { content: ''; width: 12px; height: 10px; border-block: 1px solid currentColor; background: linear-gradient(currentColor, currentColor) center / 12px 1px no-repeat; }
.catalog-status { margin: auto 8px 0; display: flex; align-items: center; gap: 8px; color: var(--muted); font-size: 12px; line-height: 1.3; }
.status-dot { width: 7px; height: 7px; border-radius: 50%; background: #7b7479; flex: none; }
.status-dot.online { background: #4f795a; }
.status-dot.offline { background: #ad4749; }
.workspace { min-width: 0; padding: 44px clamp(24px, 4.1vw, 64px) 48px; }
.workspace:focus, .page-header h1:focus { outline: none; }
.workspace-content { max-width: 1280px; margin: 0 auto; }
.page-header { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 32px; }
.page-header h1 { margin: 0; font-size: clamp(2.1rem, 4vw, 3.4rem); font-weight: 560; line-height: 1.1; letter-spacing: -.055em; }
.refresh { flex-shrink: 0; }
.notice { margin-bottom: 20px; }

@media (max-width: 1000px) {
  .app-shell { grid-template-columns: 192px minmax(0, 1fr); }
  .workspace { padding: 32px 24px 40px; }
}

@media (max-width: 740px) {
  .app-shell { display: block; }
  .sidebar { position: static; min-height: auto; padding: 16px 16px 0; border-right: 0; border-bottom: 1px solid var(--line); }
  .product-name { margin: 0 0 12px; }
  .navigation { display: flex; gap: 12px; flex-wrap: wrap; }
  .navigation button { padding: 8px 4px; border: 0; border-bottom: 2px solid transparent; border-radius: 0; }
  .navigation button[aria-current='page'] { border-color: var(--accent); background: transparent; }
  .catalog-status { position: absolute; top: 30px; right: 16px; margin: 0; }
  .workspace { padding: 24px 16px 32px; }
  .page-header { flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }
}

@media (max-width: 355px) {
  .catalog-status { max-width: 120px; top: 23px; }
}
</style>
