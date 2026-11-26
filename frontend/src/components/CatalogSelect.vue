<script setup lang="ts">
import { computed, useId } from 'vue'
import type { CatalogItem } from '../api'

const selection = defineModel<number | null>({ required: true })
const { options, showId = true } = defineProps<{
  label: string
  placeholder: string
  options: readonly CatalogItem[]
  required?: boolean
  disabled?: boolean
  showId?: boolean
}>()
const id = useId()
const selected = computed<number | ''>({
  get: () => selection.value ?? '',
  set: (value) => { selection.value = value === '' ? null : value },
})
const selectedName = computed(() => options.find((option) => option.id === selection.value)?.name)
</script>

<template>
  <div class="field">
    <label :for="id" class="field-label">{{ label }}</label>
    <span class="select-shell">
      <select :id="id" v-model="selected" class="field-control" :required="required" :disabled="disabled || !options.length" :title="selectedName">
        <option value="" disabled>{{ options.length ? placeholder : 'Нет доступных вариантов' }}</option>
        <option v-for="option in options" :key="option.id" :value="option.id">{{ showId ? `${option.name} (#${option.id})` : option.name }}</option>
      </select>
    </span>
  </div>
</template>
