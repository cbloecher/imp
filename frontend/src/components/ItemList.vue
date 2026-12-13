<script setup lang="ts">
import { ref } from 'vue'
import type { Item } from '../types'

const props = defineProps<{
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
  reorder: [sourceId: string, targetId: string]
  dropOnProcess: [sourceId: string, processId: string]
}>()

const draggedItemId = ref<string | null>(null)
const dragOverItemId = ref<string | null>(null)
const dragOverMode = ref<'reorder' | 'process' | null>(null)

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

function startDrag(event: DragEvent, item: Item) {
  draggedItemId.value = item.id
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'copyMove'
    event.dataTransfer.setData('application/x-imp-item-id', item.id)
    event.dataTransfer.setData('text/plain', item.id)
  }
}

function endDrag() {
  draggedItemId.value = null
  dragOverItemId.value = null
  dragOverMode.value = null
}

function dropMode(target: Item): 'reorder' | 'process' | null {
  const source = props.items.find(entry => entry.id === draggedItemId.value)
  if (!source || source.id === target.id) return null

  if (props.sprintMode) {
    if (
      !props.sprintLocked &&
      source.sprint_kind &&
      source.sprint_kind === target.sprint_kind
    ) {
      return 'reorder'
    }
    return null
  }

  if (target.type === 'process') return 'process'
  return null
}

function dragOver(event: DragEvent, target: Item) {
  const mode = dropMode(target)
  if (!mode) return
  event.preventDefault()
  dragOverItemId.value = target.id
  dragOverMode.value = mode
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = mode === 'reorder' ? 'move' : 'link'
  }
}

function dragLeave(target: Item) {
  if (dragOverItemId.value === target.id) {
    dragOverItemId.value = null
    dragOverMode.value = null
  }
}

function drop(event: DragEvent, target: Item) {
  const sourceId =
    draggedItemId.value ||
    event.dataTransfer?.getData('application/x-imp-item-id') ||
    event.dataTransfer?.getData('text/plain') ||
    ''
  const mode = dropMode(target)

  dragOverItemId.value = null
  dragOverMode.value = null

  if (!sourceId || !mode) return
  event.preventDefault()

  if (mode === 'reorder') emit('reorder', sourceId, target.id)
  else emit('dropOnProcess', sourceId, target.id)
}
</script>

<template>
  <div class="item-list">
    <div
      v-for="item in items"
      :key="item.id"
      class="item-entry"
      :class="{
        selected: selectedId === item.id,
        dragging: draggedItemId === item.id,
        'drag-over-reorder': dragOverItemId === item.id && dragOverMode === 'reorder',
        'drag-over-process': dragOverItemId === item.id && dragOverMode === 'process',
      }"
      :draggable="true"
      @dragstart="startDrag($event, item)"
      @dragend="endDrag"
      @dragover="dragOver($event, item)"
      @dragleave="dragLeave(item)"
      @drop="drop($event, item)"
    >
      <div
        class="item-drag-handle"
        title="Ziehen: Context, Vorgang oder Sprint-Reihenfolge"
      >
        <i class="bi bi-grip-vertical" />
      </div>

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
