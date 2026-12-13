<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type {
  Context,
  Item,
  ItemEvent,
  ItemRelations,
  ItemRelationType,
  Principal,
  RelationItem,
  Tag,
} from '../types'

const props = defineProps<{
  item: Item
  contexts: Context[]
  tags: Tag[]
  principals: Principal[]
  relations: ItemRelations
  history: ItemEvent[]
  relationCandidates: Item[]
  sprintLocked?: boolean
}>()

const emit = defineEmits<{
  save: [payload: Record<string, unknown>]
  sprint: [included: boolean, kind: string]
  createTag: [name: string]
  renameTag: [id: string, name: string]
  createChild: [title: string, type: 'action' | 'process']
  openRelated: [itemId: string]
  addPrincipal: [principalId: string, relationType: string]
  removePrincipal: [relationId: string]
  addRelation: [
    targetItemId: string,
    relationType: ItemRelationType,
    direction: 'incoming' | 'outgoing',
  ]
  removeRelation: [relationId: string]
}>()

const draft = reactive({
  title: '',
  description: '',
  type: 'idea',
  state: 'open',
  due_at: '',
  review_after: '',
  context_ids: [] as string[],
  tag_ids: [] as string[],
})

const newTag = ref('')
const childTitle = ref('')
const childType = ref<'action' | 'process'>('action')
const principalId = ref('')
const principalRole = ref('responsible')
const relationTargetId = ref('')
const relationPreset = ref('part_of:outgoing')
const historyExpanded = ref(false)

type RelationDirection = 'incoming' | 'outgoing'

const relationOptions: Array<{
  type: ItemRelationType
  direction: RelationDirection
  label: string
}> = [
  { type: 'part_of', direction: 'outgoing', label: 'ist Teil von' },
  { type: 'part_of', direction: 'incoming', label: 'enthält' },
  { type: 'depends_on', direction: 'outgoing', label: 'hängt ab von' },
  { type: 'depends_on', direction: 'incoming', label: 'wird benötigt von' },
  { type: 'blocks', direction: 'outgoing', label: 'blockiert' },
  { type: 'blocks', direction: 'incoming', label: 'wird blockiert von' },
  { type: 'related', direction: 'outgoing', label: 'ist verbunden mit' },
  { type: 'follows', direction: 'outgoing', label: 'folgt auf' },
  { type: 'follows', direction: 'incoming', label: 'wird gefolgt von' },
  { type: 'derived_from', direction: 'outgoing', label: 'ist abgeleitet von' },
  { type: 'derived_from', direction: 'incoming', label: 'ist Ursprung von' },
]

const contextSections: Array<{ key: Context['kind']; label: string }> = [
  { key: 'organisation', label: 'Organisation' },
  { key: 'function', label: 'Funktion' },
  { key: 'topic', label: 'Thema' },
]

const contextGroups = computed(() => ({
  organisation: props.contexts.filter(entry => entry.kind === 'organisation'),
  function: props.contexts.filter(entry => entry.kind === 'function'),
  topic: props.contexts.filter(entry => entry.kind === 'topic'),
}))

function reset() {
  draft.title = props.item.title
  draft.description = props.item.description
  draft.type = props.item.type
  draft.state = props.item.state
  draft.due_at = props.item.due_at || ''
  draft.review_after = props.item.review_after || ''
  draft.context_ids = props.item.contexts.map(entry => entry.id)
  draft.tag_ids = props.item.tags.map(entry => entry.id)
  childTitle.value = ''
  childType.value = 'action'
  relationTargetId.value = ''
}

watch(() => props.item.id, reset, { immediate: true })
watch(() => props.item, reset, { deep: true })

function save() {
  emit('save', {
    ...draft,
    due_at: draft.due_at || null,
    review_after: draft.review_after || null,
  })
}

function addTag() {
  const name = newTag.value.trim()
  if (!name) return
  emit('createTag', name)
  newTag.value = ''
}

function renameTag(tag: Tag) {
  const name = window.prompt('Tag umbenennen', tag.name)?.trim()
  if (name && name !== tag.name) emit('renameTag', tag.id, name)
}

function addChild() {
  const title = childTitle.value.trim()
  if (!title) return
  emit('createChild', title, childType.value)
  childTitle.value = ''
}

function addPrincipalRelation() {
  if (!principalId.value || !principalRole.value) return
  emit('addPrincipal', principalId.value, principalRole.value)
}

function addItemRelation() {
  if (!relationTargetId.value) return
  const option = relationOptions.find(
    entry => `${entry.type}:${entry.direction}` === relationPreset.value,
  )
  if (!option) return
  emit('addRelation', relationTargetId.value, option.type, option.direction)
  relationTargetId.value = ''
}

function relationLabel(relation: RelationItem) {
  const match = relationOptions.find(
    entry =>
      entry.type === relation.relation_type &&
      (relation.relation_type === 'related' || entry.direction === relation.direction),
  )
  return match?.label || relation.relation_type
}

function itemFieldLabel(field: string) {
  return {
    title: 'Titel',
    description: 'Beschreibung',
    type: 'Typ',
    state: 'Status',
    due_at: 'Fälligkeit',
    review_after: 'Wiedervorlage',
  }[field] || field
}

function eventLabel(event: ItemEvent) {
  return {
    'item.created': 'Erfasst',
    'item.updated': 'Item geändert',
    'contexts.changed': 'Context geändert',
    'tags.changed': 'Tags geändert',
    'principal.added': 'Person/Gruppe zugeordnet',
    'principal.removed': 'Person/Gruppe entfernt',
    'relation.added': 'Beziehung angelegt',
    'relation.removed': 'Beziehung gelöst',
    'bundle.created': 'Paket gebildet',
    'sprint.added': 'In Sprint aufgenommen',
    'sprint.removed': 'Aus Sprint entfernt',
    'sprint.kind_changed': 'Sprint-Priorität geändert',
    'sprint.carried_over': 'In nächsten Sprint übernommen',
  }[event.event_type] || event.event_type
}

function eventDetail(event: ItemEvent) {
  const data = event.data || {}

  if (event.event_type === 'item.created') {
    return data.title ? `${data.type || 'Item'} · ${data.title}` : ''
  }

  if (event.event_type === 'item.updated') {
    return Object.keys(data.changes || {})
      .map(itemFieldLabel)
      .join(', ')
  }

  if (event.event_type === 'contexts.changed' || event.event_type === 'tags.changed') {
    const added = (data.added || []).map((entry: any) => entry.name).filter(Boolean)
    const removed = (data.removed || []).map((entry: any) => entry.name).filter(Boolean)
    return [
      added.length ? `+ ${added.join(', ')}` : '',
      removed.length ? `− ${removed.join(', ')}` : '',
    ].filter(Boolean).join(' · ')
  }

  if (event.event_type.startsWith('principal.')) {
    const principal = data.principal?.name || 'Principal'
    return `${principalRoleLabel(data.relation_type || '')}: ${principal}`
  }

  if (event.event_type.startsWith('relation.')) {
    const other = data.other_item?.title || 'Item'
    const key = `${data.relation_type}:${data.direction}`
    const option = relationOptions.find(
      entry => `${entry.type}:${entry.direction}` === key,
    )
    return `${option?.label || data.relation_type || 'Beziehung'} · ${other}`
  }

  if (event.event_type === 'bundle.created') {
    const count = Array.isArray(data.children) ? data.children.length : 0
    return `${count} Items gebündelt`
  }

  if (event.event_type === 'sprint.added' || event.event_type === 'sprint.removed') {
    return `${data.date || ''} · ${data.kind === 'focus' ? 'Fokus' : 'Optional'}`
  }

  if (event.event_type === 'sprint.kind_changed') {
    return `${data.date || ''} · ${data.from || ''} → ${data.to || ''}`
  }

  if (event.event_type === 'sprint.carried_over') {
    return `${data.from_date || ''} → ${data.to_date || ''} · ${data.kind || ''}`
  }

  return ''
}

function eventTime(value: string) {
  return new Date(value).toLocaleString('de-DE', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

const visibleHistory = computed(() =>
  historyExpanded.value ? props.history : props.history.slice(0, 8),
)

function principalRoleLabel(type: string) {
  return {
    requester: 'Auftraggeber',
    responsible: 'verantwortlich',
    delegated_to: 'delegiert an',
    waiting_for: 'wartet auf',
    blocked_by: 'blockiert durch',
    participant: 'beteiligt',
  }[type] || type
}

const sourceBadge = computed(() => props.item.source?.source_state || null)
const children = computed(() =>
  props.relations.incoming.filter(relation => relation.relation_type === 'part_of')
)
const parents = computed(() =>
  props.relations.outgoing.filter(relation => relation.relation_type === 'part_of')
)
const otherRelations = computed(() => [
  ...props.relations.incoming.filter(relation => relation.relation_type !== 'part_of'),
  ...props.relations.outgoing.filter(relation => relation.relation_type !== 'part_of'),
])
</script>

<template>
  <div class="detail-panel p-3">
    <div class="d-flex align-items-start justify-content-between gap-2 mb-3">
      <div class="flex-grow-1">
        <input v-model="draft.title" class="form-control form-control-lg fw-semibold" />
        <div class="small text-secondary mt-1">ID {{ item.id }}</div>
      </div>
      <button class="btn btn-primary" @click="save">Speichern</button>
    </div>

    <div v-if="item.source" class="alert alert-light border py-2">
      <strong>{{ item.source.source_name }}</strong>
      <span class="ms-2">{{ item.source.external_id }}</span>
      <span class="badge text-bg-secondary ms-2">{{ sourceBadge }}</span>
    </div>

    <label class="form-label">Beschreibung</label>
    <textarea v-model="draft.description" class="form-control mb-3" rows="5" />

    <div class="card mb-3">
      <div class="card-header d-flex align-items-center justify-content-between">
        <strong>Item-Beziehungen</strong>
        <span v-if="children.length" class="badge text-bg-light border">
          {{ children.length }} enthalten
        </span>
      </div>

      <div v-if="parents.length || children.length" class="list-group list-group-flush">
        <div
          v-for="relation in parents"
          :key="relation.relation_id"
          class="list-group-item d-flex align-items-center gap-2 py-2"
        >
          <span class="small text-secondary">Teil von</span>
          <button
            type="button"
            class="btn btn-link text-start p-0 flex-grow-1 text-decoration-none"
            @click="emit('openRelated', relation.item_id)"
          >
            {{ relation.title }}
          </button>
          <button
            class="btn btn-sm btn-link text-danger p-0"
            type="button"
            title="Beziehung lösen"
            @click="emit('removeRelation', relation.relation_id)"
          >
            <i class="bi bi-x-lg" />
          </button>
        </div>

        <div
          v-for="relation in children"
          :key="relation.relation_id"
          class="list-group-item d-flex align-items-center gap-2 py-2"
        >
          <i class="bi bi-arrow-return-right text-secondary" />
          <button
            type="button"
            class="btn btn-link text-start p-0 flex-grow-1 text-decoration-none"
            @click="emit('openRelated', relation.item_id)"
          >
            {{ relation.title }}
          </button>
          <span class="badge text-bg-secondary">
            {{ relation.type === 'process' ? 'Teilvorgang' : 'Aktion' }}
          </span>
          <span v-if="relation.state === 'done'" class="badge text-bg-success">erledigt</span>
          <button
            class="btn btn-sm btn-link text-danger p-0"
            type="button"
            title="Aus Vorgang lösen"
            @click="emit('removeRelation', relation.relation_id)"
          >
            <i class="bi bi-x-lg" />
          </button>
        </div>
      </div>

      <div v-if="item.type === 'process'" class="card-body border-top">
        <label class="form-label small">Vorgang zerlegen</label>
        <div class="input-group input-group-sm">
          <select v-model="childType" class="form-select flex-grow-0 structure-type-select">
            <option value="action">Aktion</option>
            <option value="process">Teilvorgang</option>
          </select>
          <input
            v-model="childTitle"
            class="form-control"
            placeholder="Neuer Schritt …"
            @keyup.enter="addChild"
          />
          <button class="btn btn-outline-primary" type="button" @click="addChild">+</button>
        </div>
      </div>

      <div v-if="otherRelations.length" class="list-group list-group-flush border-top">
        <div
          v-for="relation in otherRelations"
          :key="relation.relation_id"
          class="list-group-item d-flex align-items-center gap-2 py-2"
        >
          <span class="badge text-bg-light border text-body">
            {{ relationLabel(relation) }}
          </span>
          <button
            type="button"
            class="btn btn-link text-start p-0 flex-grow-1 text-decoration-none"
            @click="emit('openRelated', relation.item_id)"
          >
            {{ relation.title }}
          </button>
          <button
            class="btn btn-sm btn-link text-danger p-0"
            type="button"
            title="Beziehung lösen"
            @click="emit('removeRelation', relation.relation_id)"
          >
            <i class="bi bi-x-lg" />
          </button>
        </div>
      </div>

      <div class="card-body border-top">
        <label class="form-label small">Bestehendes Item verknüpfen</label>
        <div class="input-group input-group-sm">
          <select v-model="relationPreset" class="form-select relation-type-select">
            <option
              v-for="option in relationOptions"
              :key="`${option.type}:${option.direction}`"
              :value="`${option.type}:${option.direction}`"
            >
              {{ option.label }}
            </option>
          </select>
          <select v-model="relationTargetId" class="form-select">
            <option value="">Item auswählen …</option>
            <option
              v-for="candidate in relationCandidates"
              :key="candidate.id"
              :value="candidate.id"
            >
              {{ candidate.title }}
            </option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            :disabled="!relationTargetId"
            @click="addItemRelation"
          >
            +
          </button>
        </div>
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header d-flex align-items-center justify-content-between">
        <strong>Historie</strong>
        <span class="badge text-bg-light border">{{ history.length }}</span>
      </div>
      <div v-if="history.length" class="item-history-list">
        <div
          v-for="event in visibleHistory"
          :key="event.id"
          class="item-history-row"
        >
          <div class="item-history-dot" />
          <div class="min-w-0 flex-grow-1">
            <div class="d-flex align-items-center gap-2">
              <strong class="small">{{ eventLabel(event) }}</strong>
              <span class="small text-secondary ms-auto">{{ eventTime(event.created_at) }}</span>
            </div>
            <div v-if="eventDetail(event)" class="small text-secondary text-truncate">
              {{ eventDetail(event) }}
            </div>
            <div v-if="event.actor_name" class="small text-secondary">
              durch {{ event.actor_name }}
            </div>
          </div>
        </div>
        <button
          v-if="history.length > 8"
          class="btn btn-sm btn-link w-100"
          type="button"
          @click="historyExpanded = !historyExpanded"
        >
          {{ historyExpanded ? 'Weniger anzeigen' : `Alle ${history.length} anzeigen` }}
        </button>
      </div>
      <div v-else class="card-body small text-secondary">
        Noch keine protokollierten Änderungen.
      </div>
    </div>

    <div class="card mb-3">
      <div class="card-header">Personen / Gruppen</div>
      <div class="card-body">
        <div class="d-flex flex-wrap gap-1 mb-3">
          <span
            v-for="relation in item.principal_relations"
            :key="relation.id"
            class="badge text-bg-light border text-body d-inline-flex align-items-center gap-1"
          >
            <span class="text-secondary">{{ principalRoleLabel(relation.relation_type) }}:</span>
            {{ relation.principal.name }}
            <button
              type="button"
              class="btn-close principal-edge-remove"
              aria-label="Zuordnung entfernen"
              @click="emit('removePrincipal', relation.id)"
            />
          </span>
          <span v-if="!item.principal_relations.length" class="text-secondary small">
            Noch keine Person oder Gruppe zugeordnet.
          </span>
        </div>

        <div class="input-group input-group-sm">
          <select v-model="principalId" class="form-select">
            <option value="">Person / Gruppe</option>
            <option v-for="principal in principals" :key="principal.id" :value="principal.id">
              {{ principal.name }} · {{ principal.kind === 'group' ? 'Gruppe' : 'Person' }}
            </option>
          </select>
          <select v-model="principalRole" class="form-select">
            <option value="requester">Auftraggeber</option>
            <option value="responsible">verantwortlich</option>
            <option value="delegated_to">delegiert an</option>
            <option value="waiting_for">wartet auf</option>
            <option value="blocked_by">blockiert durch</option>
            <option value="participant">beteiligt</option>
          </select>
          <button class="btn btn-outline-primary" type="button" @click="addPrincipalRelation">+</button>
        </div>
      </div>
    </div>

    <div class="row g-2 mb-3">
      <div class="col-md-6">
        <label class="form-label">Typ</label>
        <select v-model="draft.type" class="form-select">
          <option value="idea">Idee</option>
          <option value="action">Aktion</option>
          <option value="commitment">Verbindliche Aufgabe</option>
          <option value="process">Vorgang / Paket</option>
          <option value="waiting">Warten</option>
          <option value="reference">Referenz</option>
        </select>
      </div>
      <div class="col-md-6">
        <label class="form-label">Bearbeitungsstatus</label>
        <select v-model="draft.state" class="form-select">
          <option value="open">Offen</option>
          <option value="active">In Bearbeitung</option>
          <option value="done">Erledigt</option>
          <option value="cancelled">Verworfen</option>
          <option value="archived">Archiviert</option>
        </select>
      </div>
    </div>

    <div class="d-flex align-items-center gap-3 mb-3">
      <div class="form-check form-switch mb-0">
        <input
          id="sprint-switch"
          class="form-check-input"
          type="checkbox"
          :checked="item.in_current_sprint"
          :disabled="sprintLocked"
          @change="emit('sprint', ($event.target as HTMLInputElement).checked, item.sprint_kind || 'focus')"
        />
        <label class="form-check-label" for="sprint-switch">
          Im nächsten Sprint
          <span v-if="sprintLocked" class="text-secondary">(abgeschlossen)</span>
        </label>
      </div>
      <select
        v-if="item.in_current_sprint"
        class="form-select form-select-sm sprint-kind-select"
        :value="item.sprint_kind || 'focus'"
        :disabled="sprintLocked"
        @change="emit('sprint', true, ($event.target as HTMLSelectElement).value)"
      >
        <option value="focus">Fokus</option>
        <option value="optional">Optional</option>
      </select>
    </div>

    <div class="row g-2 mb-3">
      <div class="col-md-6">
        <label class="form-label">Fällig</label>
        <input v-model="draft.due_at" type="date" class="form-control" />
      </div>
      <div class="col-md-6">
        <label class="form-label">Wiedervorlage</label>
        <input v-model="draft.review_after" type="date" class="form-control" />
      </div>
    </div>

    <div class="row g-2">
      <div
        v-for="section in contextSections"
        :key="section.key"
        class="col-md-4"
      >
        <label class="form-label">{{ section.label }}</label>
        <select v-model="draft.context_ids" class="form-select" multiple size="5">
          <option
            v-for="entry in contextGroups[section.key]"
            :key="entry.id"
            :value="entry.id"
          >
            {{ entry.name }}
          </option>
        </select>
      </div>

      <div class="col-12">
        <label class="form-label">Tags</label>
        <select v-model="draft.tag_ids" class="form-select mb-2" multiple size="3">
          <option
            v-for="tag in tags"
            :key="tag.id"
            :value="tag.id"
            @dblclick="renameTag(tag)"
          >
            {{ tag.name }}
          </option>
        </select>
        <div class="input-group input-group-sm">
          <input v-model="newTag" class="form-control" placeholder="Neuer Tag" @keyup.enter="addTag" />
          <button class="btn btn-outline-secondary" type="button" @click="addTag">+</button>
        </div>
      </div>
    </div>
  </div>
</template>
