<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { SprintReview, SprintSummary } from '../types'

const props = defineProps<{
  sprintDate: string
  summary: SprintSummary | null
  review: SprintReview
  history: SprintSummary[]
}>()

const emit = defineEmits<{
  dateChange: [value: string]
  close: []
  reopen: []
  carry: [itemIds: string[]]
}>()

const selectedCarryIds = ref<string[]>([])

watch(
  () => [props.sprintDate, props.review.candidates.map(entry => entry.item_id).join(',')],
  () => {
    selectedCarryIds.value = []
  },
)

const selectedCount = computed(() => selectedCarryIds.value.length)

function localIsoDate(offsetDays = 0) {
  const value = new Date()
  value.setDate(value.getDate() + offsetDays)
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function formatDate(value?: string | null) {
  if (!value) return ''
  return new Date(`${value}T00:00:00`).toLocaleDateString('de-DE')
}

function selectAll() {
  selectedCarryIds.value = props.review.candidates.map(entry => entry.item_id)
}

function toggleCandidate(itemId: string, checked: boolean) {
  const ids = new Set(selectedCarryIds.value)
  if (checked) ids.add(itemId)
  else ids.delete(itemId)
  selectedCarryIds.value = [...ids]
}
</script>

<template>
  <div class="sprint-review-panel border-bottom">
    <div class="sprint-review-header">
      <div class="d-flex align-items-center gap-2 flex-wrap">
        <strong>Tagesplanung</strong>
        <input
          :value="sprintDate"
          type="date"
          class="form-control form-control-sm sprint-date-input"
          aria-label="Sprintdatum"
          @change="emit('dateChange', ($event.target as HTMLInputElement).value)"
        />
        <button
          class="btn btn-sm btn-outline-secondary"
          type="button"
          @click="emit('dateChange', localIsoDate())"
        >
          Heute
        </button>
        <button
          class="btn btn-sm btn-outline-secondary"
          type="button"
          @click="emit('dateChange', localIsoDate(1))"
        >
          Morgen
        </button>
        <span
          v-if="summary"
          class="badge"
          :class="summary.state === 'closed' ? 'text-bg-secondary' : 'text-bg-success'"
        >
          {{ summary.state === 'closed' ? 'abgeschlossen' : 'offen' }}
        </span>
      </div>

      <div class="d-flex align-items-center gap-2 ms-auto">
        <template v-if="summary">
          <span class="small text-secondary">
            {{ summary.done_items }} erledigt · {{ summary.open_items }} offen
          </span>
          <button
            v-if="summary.state === 'open'"
            class="btn btn-sm btn-outline-success"
            type="button"
            @click="emit('close')"
          >
            <i class="bi bi-check2-circle me-1" />
            Sprint abschließen
          </button>
          <button
            v-else
            class="btn btn-sm btn-outline-secondary"
            type="button"
            @click="emit('reopen')"
          >
            Wieder öffnen
          </button>
        </template>
        <span v-else class="small text-secondary">Noch kein Sprint für diesen Tag.</span>
      </div>
    </div>

    <div v-if="summary" class="sprint-summary-strip">
      <span><strong>{{ summary.focus_items }}</strong> Fokus</span>
      <span><strong>{{ summary.optional_items }}</strong> Optional</span>
      <span v-if="summary.state === 'closed'"><strong>{{ summary.carried_items }}</strong> übernommen</span>
      <span v-if="summary.state === 'closed'"><strong>{{ summary.pool_items }}</strong> Pool</span>
    </div>

    <div v-if="review.previous_date" class="sprint-carry-review">
      <div class="d-flex align-items-center gap-2 mb-2">
        <strong class="small">Offene Punkte vom {{ formatDate(review.previous_date) }}</strong>
        <span class="badge text-bg-light border text-body">
          {{ review.previous_state === 'closed' ? 'abgeschlossen' : 'noch offen' }}
        </span>
        <span class="small text-secondary">Nicht ausgewählte bleiben im Pool.</span>
      </div>

      <div v-if="review.candidates.length" class="sprint-candidate-list">
        <label
          v-for="candidate in review.candidates"
          :key="candidate.item_id"
          class="sprint-candidate-row"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selectedCarryIds.includes(candidate.item_id)"
            @change="toggleCandidate(candidate.item_id, ($event.target as HTMLInputElement).checked)"
          />
          <span class="flex-grow-1">{{ candidate.title }}</span>
          <span class="badge" :class="candidate.kind === 'focus' ? 'text-bg-primary' : 'text-bg-light border text-body'">
            {{ candidate.kind === 'focus' ? 'Fokus' : 'Optional' }}
          </span>
        </label>

        <div class="d-flex align-items-center gap-2 mt-2">
          <button class="btn btn-sm btn-link p-0" type="button" @click="selectAll">Alle</button>
          <button class="btn btn-sm btn-link p-0" type="button" @click="selectedCarryIds = []">Keine</button>
          <button
            class="btn btn-sm btn-primary ms-auto"
            type="button"
            :disabled="!selectedCount || summary?.state === 'closed'"
            @click="emit('carry', selectedCarryIds)"
          >
            {{ selectedCount }} übernehmen
          </button>
        </div>
      </div>
      <div v-else class="small text-secondary">Keine offenen Punkte zu übernehmen.</div>
    </div>

    <div v-if="history.length" class="sprint-history-strip">
      <span class="small text-secondary me-1">Historie:</span>
      <button
        v-for="entry in history.slice(0, 7)"
        :key="entry.id"
        class="btn btn-sm"
        :class="entry.date === sprintDate ? 'btn-secondary' : 'btn-outline-secondary'"
        type="button"
        @click="emit('dateChange', entry.date)"
      >
        {{ formatDate(entry.date) }}
        <span class="ms-1">{{ entry.done_items }}/{{ entry.total_items }}</span>
      </button>
    </div>
  </div>
</template>
