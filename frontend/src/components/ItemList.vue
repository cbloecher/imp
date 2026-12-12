<script setup lang="ts">
import type { Item } from '../types'

defineProps<{
  items: Item[]
  selectedId?: string | null
  markedIds: string[]
  sprintMode?: boolean
  sprintLocked?: boolean
}>()

const emit = defineEmits<{
  select: [item: Item]
  mark: [id: string, checked: boolean]
  move: [id: string, direction: -1 | 1]
}>()

function typeLabel(type: Item['type']) {
  return {
    idea: 'Idee',
    action: 'Aktion',
    commitment: 'Verbindlich',
    process: 'Vorgang',
    waiting: 'Warten',
    reference: 'Referenz',
  }[type]
}

function hasPrincipalRelation(item: Item, type: string) {
  return item.principal_relations.some(relation => relation.relation_type === type)
}
</script>

<template>
  <div class="item-list">
    <div
      v-for="item in items"
      :key="item.id"
      class="item-entry"
      :class="{ selected: selectedId === item.id }"
    >
      <div class="item-mark">
        <input
          class="form-check-input"
          type="checkbox"
          :checked="markedIds.includes(item.id)"
          :aria-label="`Item ${item.title} markieren`"
          @change="emit('mark', item.id, ($event.target as HTMLInputElement).checked)"
        />
      </div>

      <button type="button" class="item-row" @click="emit('select', item)">
        <div class="d-flex gap-2 align-items-start">
          <i class="bi bi-circle mt-1 text-secondary" />
          <div class="min-w-0 flex-grow-1">
            <div class="fw-semibold text-truncate">{{ item.title }}</div>
            <div class="d-flex flex-wrap gap-1 mt-1">
              <span class="badge text-bg-secondary">{{ typeLabel(item.type) }}</span>
              <span v-if="item.sprint_kind === 'focus'" class="badge text-bg-primary">Fokus</span>
              <span v-else-if="item.sprint_kind === 'optional'" class="badge text-bg-light border text-body">Optional</span>
              <span v-if="hasPrincipalRelation(item, 'delegated_to')" class="badge text-bg-info">delegiert</span>
              <span v-if="hasPrincipalRelation(item, 'waiting_for')" class="badge text-bg-warning">wartet</span>
              <span v-if="hasPrincipalRelation(item, 'blocked_by')" class="badge text-bg-danger">blockiert</span>
              <span v-if="item.review_after" class="badge border text-body">WV {{ item.review_after }}</span>
            </div>
          </div>
        </div>
      </button>

      <div v-if="sprintMode" class="sprint-order-controls">
        <button
          class="btn btn-sm btn-link text-secondary p-0"
          type="button"
          title="Nach oben"
          :disabled="sprintLocked"
          @click="emit('move', item.id, -1)"
        >
          <i class="bi bi-chevron-up" />
        </button>
        <button
          class="btn btn-sm btn-link text-secondary p-0"
          type="button"
          title="Nach unten"
          :disabled="sprintLocked"
          @click="emit('move', item.id, 1)"
        >
          <i class="bi bi-chevron-down" />
        </button>
      </div>
    </div>

    <div v-if="!items.length" class="p-4 text-secondary text-center">
      Keine Einträge in dieser Ansicht.
    </div>
  </div>
</template>
