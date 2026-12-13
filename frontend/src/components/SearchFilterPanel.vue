<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type {
  FacetFilters,
  FacetOption,
  Facets,
  SavedView,
} from '../types'

const props = defineProps<{
  facets: Facets
  filters: FacetFilters
  savedViews: SavedView[]
  activeSavedViewId?: string | null
}>()

const emit = defineEmits<{
  change: [filters: FacetFilters]
  applySaved: [viewId: string]
  saveCurrent: []
  updateSaved: [viewId: string]
  deleteSaved: [viewId: string]
}>()

const expanded = ref(false)
const searchText = ref(props.filters.q)
let searchTimer: number | undefined

const filterFields: Array<
  'context_ids' | 'principal_ids' | 'tag_ids' | 'states' | 'types'
> = ['context_ids', 'principal_ids', 'tag_ids', 'states', 'types']

const activeFacetCount = computed(
  () =>
    props.filters.context_ids.length +
    props.filters.principal_ids.length +
    props.filters.tag_ids.length +
    props.filters.states.length +
    props.filters.types.length,
)

const contextGroups = computed(() => ({
  organisation: props.facets.contexts.filter(entry => entry.kind === 'organisation'),
  function: props.facets.contexts.filter(entry => entry.kind === 'function'),
  topic: props.facets.contexts.filter(entry => entry.kind === 'topic'),
}))

watch(
  () => props.filters.q,
  value => {
    searchText.value = value
  },
)

function cloneFilters(): FacetFilters {
  return {
    q: props.filters.q,
    context_ids: [...props.filters.context_ids],
    principal_ids: [...props.filters.principal_ids],
    tag_ids: [...props.filters.tag_ids],
    states: [...props.filters.states],
    types: [...props.filters.types],
  }
}

function updateSearch(value: string) {
  searchText.value = value
  if (searchTimer) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    emit('change', { ...cloneFilters(), q: searchText.value.trim() })
  }, 250)
}

function toggle(
  field: 'context_ids' | 'principal_ids' | 'tag_ids' | 'states' | 'types',
  key: string,
) {
  const next = cloneFilters()
  const values = new Set(next[field])
  if (values.has(key)) values.delete(key)
  else values.add(key)
  next[field] = [...values]
  emit('change', next)
}

function clearAll() {
  searchText.value = ''
  emit('change', {
    q: '',
    context_ids: [],
    principal_ids: [],
    tag_ids: [],
    states: [],
    types: [],
  })
}

function visible(
  option: FacetOption,
  field: 'context_ids' | 'principal_ids' | 'tag_ids' | 'states' | 'types',
) {
  return option.count > 0 || props.filters[field].includes(option.key)
}

function selected(
  field: 'context_ids' | 'principal_ids' | 'tag_ids' | 'states' | 'types',
  key: string,
) {
  return props.filters[field].includes(key)
}

function stateLabel(value: string) {
  return {
    open: 'Offen',
    active: 'In Bearbeitung',
    done: 'Erledigt',
    cancelled: 'Verworfen',
    archived: 'Archiviert',
  }[value] || value
}

function typeLabel(value: string) {
  return {
    idea: 'Idee',
    action: 'Aktion',
    commitment: 'Verbindlich',
    process: 'Vorgang',
    waiting: 'Warten',
    reference: 'Referenz',
  }[value] || value
}

function optionLabel(
  field: 'context_ids' | 'principal_ids' | 'tag_ids' | 'states' | 'types',
  key: string,
) {
  if (field === 'states') return stateLabel(key)
  if (field === 'types') return typeLabel(key)
  const source =
    field === 'context_ids'
      ? props.facets.contexts
      : field === 'principal_ids'
        ? props.facets.principals
        : props.facets.tags
  return source.find(entry => entry.key === key)?.label || key
}

function applySaved(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  if (value) emit('applySaved', value)
}
</script>

<template>
  <div class="filter-shell border-bottom">
    <div class="filter-toolbar">
      <div class="input-group input-group-sm filter-search">
        <span class="input-group-text"><i class="bi bi-search" /></span>
        <input
          :value="searchText"
          class="form-control"
          placeholder="Items durchsuchen …"
          @input="updateSearch(($event.target as HTMLInputElement).value)"
          @keyup.enter="emit('change', { ...cloneFilters(), q: searchText.trim() })"
        />
        <button
          v-if="searchText"
          class="btn btn-outline-secondary"
          type="button"
          title="Suche löschen"
          @click="updateSearch('')"
        >
          <i class="bi bi-x-lg" />
        </button>
      </div>

      <button
        class="btn btn-sm"
        :class="expanded ? 'btn-primary' : 'btn-outline-secondary'"
        type="button"
        @click="expanded = !expanded"
      >
        <i class="bi bi-funnel me-1" />
        Filter
        <span v-if="activeFacetCount" class="badge text-bg-light text-body ms-1">
          {{ activeFacetCount }}
        </span>
      </button>

      <select
        class="form-select form-select-sm saved-view-select"
        :value="activeSavedViewId || ''"
        aria-label="Gespeicherte View"
        @change="applySaved"
      >
        <option value="">Gespeicherte Views …</option>
        <option v-for="view in savedViews" :key="view.id" :value="view.id">
          {{ view.name }}
        </option>
      </select>

      <button
        class="btn btn-sm btn-outline-secondary"
        type="button"
        title="Aktuelle Filter als View speichern"
        @click="emit('saveCurrent')"
      >
        <i class="bi bi-bookmark-plus" />
      </button>

      <button
        v-if="activeSavedViewId"
        class="btn btn-sm btn-outline-secondary"
        type="button"
        title="Gespeicherte View aktualisieren"
        @click="emit('updateSaved', activeSavedViewId)"
      >
        <i class="bi bi-save" />
      </button>

      <button
        v-if="activeSavedViewId"
        class="btn btn-sm btn-outline-danger"
        type="button"
        title="Gespeicherte View löschen"
        @click="emit('deleteSaved', activeSavedViewId)"
      >
        <i class="bi bi-trash" />
      </button>

      <span class="small text-secondary ms-auto">
        {{ facets.total }} Treffer
      </span>

      <button
        v-if="activeFacetCount || filters.q"
        class="btn btn-sm btn-link"
        type="button"
        @click="clearAll"
      >
        Zurücksetzen
      </button>
    </div>

    <div
      v-if="activeFacetCount"
      class="active-filter-strip"
    >
      <template
        v-for="field in filterFields"
        :key="field"
      >
        <button
          v-for="key in filters[field]"
          :key="`${field}:${key}`"
          type="button"
          class="badge rounded-pill text-bg-light border text-body active-filter-chip"
          @click="toggle(field, key)"
        >
          {{ optionLabel(field, key) }}
          <i class="bi bi-x ms-1" />
        </button>
      </template>
    </div>

    <div v-if="expanded" class="facet-panel">
      <div class="facet-column">
        <strong class="facet-heading">Organisation</strong>
        <label
          v-for="entry in contextGroups.organisation.filter(value => visible(value, 'context_ids'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('context_ids', entry.key)"
            @change="toggle('context_ids', entry.key)"
          />
          <span class="flex-grow-1">{{ entry.label }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>

        <strong class="facet-heading mt-3">Funktion</strong>
        <label
          v-for="entry in contextGroups.function.filter(value => visible(value, 'context_ids'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('context_ids', entry.key)"
            @change="toggle('context_ids', entry.key)"
          />
          <span class="flex-grow-1">{{ entry.label }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>

        <strong class="facet-heading mt-3">Thema</strong>
        <label
          v-for="entry in contextGroups.topic.filter(value => visible(value, 'context_ids'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('context_ids', entry.key)"
            @change="toggle('context_ids', entry.key)"
          />
          <span class="flex-grow-1">{{ entry.label }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>
      </div>

      <div class="facet-column">
        <strong class="facet-heading" title="Effektive Zuordnung inklusive verschachtelter Gruppen">
          Person / Gruppe · effektiv
        </strong>
        <label
          v-for="entry in facets.principals.filter(value => visible(value, 'principal_ids'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('principal_ids', entry.key)"
            @change="toggle('principal_ids', entry.key)"
          />
          <span class="flex-grow-1">
            {{ entry.label }}
            <span class="text-secondary small">
              · {{ entry.kind === 'group' ? 'Gruppe' : 'Person' }}
            </span>
          </span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>
      </div>

      <div class="facet-column">
        <strong class="facet-heading">Tags</strong>
        <label
          v-for="entry in facets.tags.filter(value => visible(value, 'tag_ids'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('tag_ids', entry.key)"
            @change="toggle('tag_ids', entry.key)"
          />
          <span class="flex-grow-1">{{ entry.label }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>
      </div>

      <div class="facet-column">
        <strong class="facet-heading">Status</strong>
        <label
          v-for="entry in facets.states.filter(value => visible(value, 'states'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('states', entry.key)"
            @change="toggle('states', entry.key)"
          />
          <span class="flex-grow-1">{{ stateLabel(entry.key) }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>

        <strong class="facet-heading mt-3">Typ</strong>
        <label
          v-for="entry in facets.types.filter(value => visible(value, 'types'))"
          :key="entry.key"
          class="facet-option"
        >
          <input
            class="form-check-input"
            type="checkbox"
            :checked="selected('types', entry.key)"
            @change="toggle('types', entry.key)"
          />
          <span class="flex-grow-1">{{ typeLabel(entry.key) }}</span>
          <span class="text-secondary">{{ entry.count }}</span>
        </label>
      </div>
    </div>
  </div>
</template>
