<script setup lang="ts">
defineProps<{
  countryCode: string
  countryName: string
  offerName: string
  offerId: number | null
}>()
</script>

<template>
  <aside class="route-panel" aria-labelledby="route-title">
    <h2 id="route-title" class="route-title">Маршрут трафика</h2>
    <div class="entry"><span class="entry-dot" aria-hidden="true"></span>Входящий трафик</div>
    <ol class="route-list">
      <li class="route-branch">
        <div class="route-condition">
          <span class="route-index">1</span>
          <strong>{{ countryName || 'Выбранная страна' }}</strong>
          <span v-if="countryCode" class="route-metadata">{{ countryCode }}</span>
        </div>
        <div class="route-end route-end-geo">Google</div>
      </li>
      <li class="route-branch">
        <div class="route-condition">
          <span class="route-index">2</span>
          <strong>Остальной трафик</strong>
        </div>
        <div class="route-end">
          {{ offerName || 'Выбранный оффер' }}
          <span v-if="offerId !== null" class="route-metadata">#{{ offerId }}</span>
        </div>
      </li>
    </ol>
    <p class="route-caption">Keitaro проверит потоки сверху вниз</p>
  </aside>
</template>

<style scoped>
.route-panel { --route-line: #825f73; --route-ink: #fff6f8; --route-accent: #ffc0ac; min-width: 0; padding: 24px; align-self: start; color: var(--route-ink); background: #362635; border-radius: var(--radius); }
.route-title { font-size: 22px; line-height: 1.2; letter-spacing: -.035em; font-weight: 570; }
.entry { display: flex; gap: 10px; align-items: center; margin: 28px 0 0; font-size: 13px; color: #e2cad9; }
.entry-dot { display: block; width: 9px; height: 9px; margin-inline: 5px; border: 2px solid var(--route-accent); border-radius: 50%; flex: none; }
.route-list { position: relative; display: grid; gap: 12px; margin: 0; padding: 16px 0 0 30px; list-style: none; }
.route-list::before { content: ''; position: absolute; top: 0; left: 9px; bottom: 49px; width: 1px; background: var(--route-line); }
.route-branch { position: relative; min-width: 0; padding: 10px 12px; background: #453343; border: 1px solid #6f5264; border-radius: 6px; }
.route-branch::before { content: ''; position: absolute; left: -22px; top: 22px; width: 21px; height: 1px; background: var(--route-line); }
.route-branch:last-child::after { content: ''; position: absolute; left: -22px; top: -14px; width: 1px; height: 36px; background: var(--route-line); }
.route-condition { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; color: #f6e2ee; font-size: 12px; overflow-wrap: anywhere; }
.route-condition strong { font-weight: 500; }
.route-index { display: grid; place-items: center; width: 20px; height: 20px; border: 1px solid #9b788b; border-radius: 4px; color: #ffe4da; font-size: 11px; font-variant-numeric: tabular-nums; }
.route-end { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; padding-left: 28px; margin-top: 4px; font-size: 15px; font-weight: 560; overflow-wrap: anywhere; }
.route-end-geo { color: var(--route-accent); }
.route-metadata { color: #e2cad9; font-size: 11px; font-variant-numeric: tabular-nums; font-weight: 480; }
.route-caption { margin: 20px 0 0 30px; color: #e2cad9; font-size: 12px; }

@media (max-width: 400px) {
  .route-panel { padding: 20px; }
}
</style>
