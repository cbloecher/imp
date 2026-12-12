<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type {
  Context,
  Item,
  ItemRelations,
  Principal,
  Tag,
} from '../types'

const props = defineProps<{
  item: Item
  contexts: Context[]
  tags: Tag[]
  principals: Principal[]
  relations: ItemRelations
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

    <div
      v-if="item.type === 'process' || children.length || parents.length || otherRelations.length"
      class="card mb-3"
    >
      <div class="card-header d-flex align-items-center justify-content-between">
        <strong>Struktur</strong>
        <span v-if="children.length" class="badge text-bg-light border">
          {{ children.length }} enthalten
        </span>
      </div>

      <div v-if="parents.length" class="list-group list-group-flush">
        <button
          v-for="relation in parents"
          :key="relation.relation_id"
          type="button"
          class="list-group-item list-group-item-action py-2"
          @click="emit('openRelated', relation.item_id)"
        >
          <span class="small text-secondary me-2">Teil von</span>
          {{ relation.title }}
        </button>
      </div>

      <div v-if="children.length" class="list-group list-group-flush border-top">
        <button
          v-for="relation in children"
          :key="relation.relation_id"
          type="button"
          class="list-group-item list-group-item-action d-flex align-items-center gap-2 py-2"
          @click="emit('openRelated', relation.item_id)"
        >
          <i class="bi bi-arrow-return-right text-secondary" />
          <span class="flex-grow-1 text-start">{{ relation.title }}</span>
          <span class="badge text-bg-secondary">{{ relation.type === 'process' ? 'Teilvorgang' : 'Aktion' }}</span>
          <span v-if="relation.state === 'done'" class="badge text-bg-success">erledigt</span>
        </button>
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

      <div v-if="otherRelations.length" class="card-body border-top">
        <div class="small text-secondary mb-1">Weitere Item-Beziehungen</div>
        <div class="d-flex flex-wrap gap-1">
          <button
            v-for="relation in otherRelations"
            :key="relation.relation_id"
            class="btn btn-sm btn-outline-secondary"
            type="button"
            @click="emit('openRelated', relation.item_id)"
          >
            {{ relation.relation_type }} · {{ relation.title }}
          </button>
        </div>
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
          @change="emit('sprint', ($event.target as HTMLInputElement).checked, item.sprint_kind || 'focus')"
        />
        <label class="form-check-label" for="sprint-switch">Im nächsten Sprint</label>
      </div>
      <select
        v-if="item.in_current_sprint"
        class="form-select form-select-sm sprint-kind-select"
        :value="item.sprint_kind || 'focus'"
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
