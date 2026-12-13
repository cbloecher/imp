<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type {
  Context,
  ContextPrincipalRelation,
  ContextRelation,
  EffectivePrincipal,
  Principal,
  PrincipalRelation,
} from '../types'

const props = defineProps<{
  contexts: Context[]
  contextRelations: ContextRelation[]
  principals: Principal[]
  principalRelations: PrincipalRelation[]
  contextPrincipalRelations: ContextPrincipalRelation[]
  selectedContextId?: string | null
  selectedPrincipalId?: string | null
  effectivePrincipal?: EffectivePrincipal | null
  error?: string
}>()

const emit = defineEmits<{
  createContext: [kind: Context['kind'], name: string]
  updateContext: [contextId: string, payload: Record<string, unknown>]
  moveContext: [contextId: string, direction: -1 | 1]
  linkContext: [parentId: string, childId: string]
  unlinkContext: [relationId: string]
  selectContext: [contextId: string]
  createPrincipal: [kind: Principal['kind'], name: string]
  updatePrincipal: [principalId: string, payload: Record<string, unknown>]
  selectPrincipal: [principalId: string]
  bindExternal: [
    principalId: string,
    payload: {
      provider: string
      external_id: string
      username?: string
      display_name?: string
    },
  ]
  unbindExternal: [bindingId: string]
  linkPrincipal: [fromId: string, toId: string, relationType: string]
  unlinkPrincipal: [relationId: string]
  linkContextPrincipal: [contextId: string, principalId: string, relationType: string]
  unlinkContextPrincipal: [relationId: string]
  clearError: []
}>()

const contextKind = ref<Context['kind']>('organisation')
const contextName = ref('')
const showArchivedContexts = ref(false)
const parentContextId = ref('')
const childContextId = ref('')
const contextPrincipalId = ref('')
const contextPrincipalRole = ref('responsible')

const principalKind = ref<Principal['kind']>('person')
const principalName = ref('')
const showArchivedPrincipals = ref(false)
const membershipGroupId = ref('')

const externalProvider = ref('keycloak')
const externalId = ref('')
const externalUsername = ref('')
const externalDisplayName = ref('')

const contextDraft = reactive({
  name: '',
  description: '',
})

const principalDraft = reactive({
  name: '',
  description: '',
})

const contextKinds: Array<{ key: Context['kind']; label: string }> = [
  { key: 'organisation', label: 'Organisationen' },
  { key: 'function', label: 'Funktionen' },
  { key: 'topic', label: 'Themen' },
]

const selectedContext = computed(
  () => props.contexts.find(entry => entry.id === props.selectedContextId) || null,
)

const selectedPrincipal = computed(
  () => props.principals.find(entry => entry.id === props.selectedPrincipalId) || null,
)

const contextsByKind = computed(() => ({
  organisation: props.contexts.filter(
    entry => entry.kind === 'organisation' && (showArchivedContexts.value || !entry.archived),
  ),
  function: props.contexts.filter(
    entry => entry.kind === 'function' && (showArchivedContexts.value || !entry.archived),
  ),
  topic: props.contexts.filter(
    entry => entry.kind === 'topic' && (showArchivedContexts.value || !entry.archived),
  ),
}))

const visiblePrincipals = computed(() =>
  props.principals.filter(entry => showArchivedPrincipals.value || !entry.archived),
)

const persons = computed(() =>
  visiblePrincipals.value.filter(entry => entry.kind === 'person'),
)

const groups = computed(() =>
  visiblePrincipals.value.filter(entry => entry.kind === 'group'),
)

const activeGroups = computed(() =>
  props.principals.filter(entry => entry.kind === 'group' && !entry.archived),
)

const contextParents = computed(() =>
  props.contextRelations
    .filter(
      relation =>
        relation.child_id === props.selectedContextId &&
        relation.relation_type === 'contains',
    )
    .sort((a, b) => a.position - b.position),
)

const contextChildren = computed(() =>
  props.contextRelations
    .filter(
      relation =>
        relation.parent_id === props.selectedContextId &&
        relation.relation_type === 'contains',
    )
    .sort((a, b) => a.position - b.position),
)

const availableParentContexts = computed(() => {
  const parentIds = new Set(contextParents.value.map(entry => entry.parent_id))
  return props.contexts.filter(
    entry =>
      !entry.archived &&
      entry.id !== props.selectedContextId &&
      !parentIds.has(entry.id),
  )
})

const availableChildContexts = computed(() => {
  const childIds = new Set(contextChildren.value.map(entry => entry.child_id))
  return props.contexts.filter(
    entry =>
      !entry.archived &&
      entry.id !== props.selectedContextId &&
      !childIds.has(entry.id),
  )
})

const selectedMemberships = computed(() =>
  props.principalRelations.filter(
    relation =>
      relation.from_principal_id === props.selectedPrincipalId &&
      relation.relation_type === 'member_of',
  ),
)

const selectedMembers = computed(() =>
  props.principalRelations.filter(
    relation =>
      relation.to_principal_id === props.selectedPrincipalId &&
      relation.relation_type === 'member_of',
  ),
)

watch(
  selectedContext,
  value => {
    contextDraft.name = value?.name || ''
    contextDraft.description = value?.description || ''
    parentContextId.value = ''
    childContextId.value = ''
    contextPrincipalId.value = ''
  },
  { immediate: true },
)

watch(
  selectedPrincipal,
  value => {
    principalDraft.name = value?.name || ''
    principalDraft.description = value?.description || ''
    membershipGroupId.value = ''
    externalId.value = ''
    externalUsername.value = ''
    externalDisplayName.value = ''
  },
  { immediate: true },
)

function contextNameById(id: string) {
  return props.contexts.find(entry => entry.id === id)?.name || id
}

function principalNameById(id: string) {
  return props.principals.find(entry => entry.id === id)?.name || id
}

function kindLabel(kind: Context['kind']) {
  return {
    organisation: 'Organisation',
    function: 'Funktion',
    topic: 'Thema',
  }[kind]
}

function addContext() {
  const name = contextName.value.trim()
  if (!name) return
  emit('createContext', contextKind.value, name)
  contextName.value = ''
}

function saveContext() {
  if (!selectedContext.value) return
  const name = contextDraft.name.trim()
  if (!name) return
  emit('updateContext', selectedContext.value.id, {
    name,
    description: contextDraft.description,
  })
}

function toggleContextArchive() {
  if (!selectedContext.value || selectedContext.value.is_fallback) return
  emit('updateContext', selectedContext.value.id, {
    archived: !selectedContext.value.archived,
  })
}

function addParent() {
  if (!selectedContext.value || !parentContextId.value) return
  emit('linkContext', parentContextId.value, selectedContext.value.id)
  parentContextId.value = ''
}

function addChild() {
  if (!selectedContext.value || !childContextId.value) return
  emit('linkContext', selectedContext.value.id, childContextId.value)
  childContextId.value = ''
}

function addContextPrincipal() {
  if (!selectedContext.value || !contextPrincipalId.value) return
  emit(
    'linkContextPrincipal',
    selectedContext.value.id,
    contextPrincipalId.value,
    contextPrincipalRole.value,
  )
  contextPrincipalId.value = ''
}

function addPrincipal() {
  const name = principalName.value.trim()
  if (!name) return
  emit('createPrincipal', principalKind.value, name)
  principalName.value = ''
}

function savePrincipal() {
  if (!selectedPrincipal.value) return
  const name = principalDraft.name.trim()
  if (!name) return
  emit('updatePrincipal', selectedPrincipal.value.id, {
    name,
    description: principalDraft.description,
  })
}

function togglePrincipalArchive() {
  if (!selectedPrincipal.value) return
  emit('updatePrincipal', selectedPrincipal.value.id, {
    archived: !selectedPrincipal.value.archived,
  })
}

function addMembership() {
  if (!selectedPrincipal.value || !membershipGroupId.value) return
  emit(
    'linkPrincipal',
    selectedPrincipal.value.id,
    membershipGroupId.value,
    'member_of',
  )
  membershipGroupId.value = ''
}

function addExternalBinding() {
  if (!selectedPrincipal.value || !externalProvider.value.trim() || !externalId.value.trim()) {
    return
  }
  emit('bindExternal', selectedPrincipal.value.id, {
    provider: externalProvider.value.trim(),
    external_id: externalId.value.trim(),
    username: externalUsername.value.trim() || undefined,
    display_name: externalDisplayName.value.trim() || undefined,
  })
  externalId.value = ''
  externalUsername.value = ''
  externalDisplayName.value = ''
}
</script>

<template>
  <div class="settings-page">
    <div
      v-if="error"
      class="alert alert-danger d-flex align-items-start justify-content-between gap-3"
    >
      <div>
        <strong>Einstellung konnte nicht gespeichert werden.</strong>
        <div>{{ error }}</div>
      </div>
      <button
        type="button"
        class="btn-close"
        aria-label="Fehler schließen"
        @click="emit('clearError')"
      />
    </div>

    <div class="settings-section">
      <div class="d-flex align-items-center justify-content-between mb-3">
        <div>
          <h5 class="mb-1">Kontextstruktur</h5>
          <div class="text-secondary small">
            Organisation, Funktion und Thema sind Context-Knoten. Mehrere Eltern sind erlaubt.
          </div>
        </div>
        <label class="form-check form-switch mb-0">
          <input
            v-model="showArchivedContexts"
            class="form-check-input"
            type="checkbox"
          />
          <span class="form-check-label small">Archivierte anzeigen</span>
        </label>
      </div>

      <div class="settings-master-detail">
        <div class="card">
          <div class="card-header">Contexts</div>
          <div class="card-body border-bottom">
            <div class="input-group input-group-sm">
              <select v-model="contextKind" class="form-select settings-kind-select">
                <option value="organisation">Organisation</option>
                <option value="function">Funktion</option>
                <option value="topic">Thema</option>
              </select>
              <input
                v-model="contextName"
                class="form-control"
                placeholder="Name"
                @keyup.enter="addContext"
              />
              <button class="btn btn-primary" type="button" @click="addContext">+</button>
            </div>
          </div>

          <div class="card-body settings-master-list">
            <div
              v-for="kind in contextKinds"
              :key="kind.key"
              class="mb-3"
            >
              <div class="settings-group-heading">{{ kind.label }}</div>
              <button
                v-for="context in contextsByKind[kind.key]"
                :key="context.id"
                type="button"
                class="settings-master-row"
                :class="{
                  selected: selectedContextId === context.id,
                  archived: context.archived,
                }"
                @click="emit('selectContext', context.id)"
              >
                <span class="text-truncate">{{ context.name }}</span>
                <span v-if="context.is_fallback" class="badge text-bg-light border">Sonstige</span>
                <span v-if="context.archived" class="badge text-bg-secondary">archiviert</span>
              </button>
            </div>
          </div>
        </div>

        <div class="card">
          <template v-if="selectedContext">
            <div class="card-header d-flex align-items-center gap-2">
              <strong class="flex-grow-1">{{ selectedContext.name }}</strong>
              <span class="badge text-bg-light border">
                {{ kindLabel(selectedContext.kind) }}
              </span>
              <span v-if="selectedContext.archived" class="badge text-bg-secondary">
                archiviert
              </span>
            </div>

            <div class="card-body border-bottom">
              <div class="row g-2">
                <div class="col-md-7">
                  <label class="form-label">Name</label>
                  <input v-model="contextDraft.name" class="form-control" />
                </div>
                <div class="col-md-5 d-flex align-items-end gap-1">
                  <button class="btn btn-primary" type="button" @click="saveContext">
                    Speichern
                  </button>
                  <button
                    class="btn btn-outline-secondary"
                    type="button"
                    :disabled="selectedContext.is_fallback || selectedContext.archived"
                    title="In der Navigation nach oben"
                    @click="emit('moveContext', selectedContext.id, -1)"
                  >
                    <i class="bi bi-arrow-up" />
                  </button>
                  <button
                    class="btn btn-outline-secondary"
                    type="button"
                    :disabled="selectedContext.is_fallback || selectedContext.archived"
                    title="In der Navigation nach unten"
                    @click="emit('moveContext', selectedContext.id, 1)"
                  >
                    <i class="bi bi-arrow-down" />
                  </button>
                  <button
                    class="btn"
                    :class="selectedContext.archived ? 'btn-outline-success' : 'btn-outline-danger'"
                    type="button"
                    :disabled="selectedContext.is_fallback"
                    @click="toggleContextArchive"
                  >
                    {{ selectedContext.archived ? 'Reaktivieren' : 'Archivieren' }}
                  </button>
                </div>
                <div class="col-12">
                  <label class="form-label">Beschreibung</label>
                  <textarea v-model="contextDraft.description" class="form-control" rows="2" />
                </div>
              </div>
              <div v-if="selectedContext.is_fallback" class="form-text">
                Fallback-Context „Sonstige“ kann nicht archiviert werden.
              </div>
            </div>

            <div class="card-body border-bottom">
              <div class="settings-detail-heading">Eltern / Mehrfacheltern</div>
              <div class="list-group list-group-flush mb-2">
                <div
                  v-for="relation in contextParents"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <i class="bi bi-diagram-2 text-secondary" />
                  <span class="flex-grow-1">{{ contextNameById(relation.parent_id) }}</span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    title="Elternkante lösen"
                    @click="emit('unlinkContext', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
                <div v-if="!contextParents.length" class="text-secondary small py-1">
                  Kein Elternknoten.
                </div>
              </div>
              <div class="input-group input-group-sm">
                <select v-model="parentContextId" class="form-select">
                  <option value="">weiteren Elternknoten wählen …</option>
                  <option
                    v-for="context in availableParentContexts"
                    :key="context.id"
                    :value="context.id"
                  >
                    {{ context.name }} · {{ kindLabel(context.kind) }}
                  </option>
                </select>
                <button
                  class="btn btn-outline-primary"
                  type="button"
                  :disabled="!parentContextId"
                  @click="addParent"
                >
                  Elternkante +
                </button>
              </div>
            </div>

            <div class="card-body border-bottom">
              <div class="settings-detail-heading">Kinder</div>
              <div class="list-group list-group-flush mb-2">
                <div
                  v-for="relation in contextChildren"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <i class="bi bi-arrow-return-right text-secondary" />
                  <span class="flex-grow-1">{{ contextNameById(relation.child_id) }}</span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    title="Kindkante lösen"
                    @click="emit('unlinkContext', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
              </div>
              <div class="input-group input-group-sm">
                <select v-model="childContextId" class="form-select">
                  <option value="">Kindknoten hinzufügen …</option>
                  <option
                    v-for="context in availableChildContexts"
                    :key="context.id"
                    :value="context.id"
                  >
                    {{ context.name }} · {{ kindLabel(context.kind) }}
                  </option>
                </select>
                <button
                  class="btn btn-outline-primary"
                  type="button"
                  :disabled="!childContextId"
                  @click="addChild"
                >
                  Kindkante +
                </button>
              </div>
            </div>

            <div class="card-body">
              <div class="settings-detail-heading">Person / Gruppe am Context</div>
              <div class="list-group list-group-flush mb-2">
                <div
                  v-for="relation in contextPrincipalRelations"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <span class="badge text-bg-light border">{{ relation.relation_type }}</span>
                  <span class="flex-grow-1">{{ relation.principal.name }}</span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    @click="emit('unlinkContextPrincipal', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
              </div>
              <div class="input-group input-group-sm">
                <select v-model="contextPrincipalId" class="form-select">
                  <option value="">Person / Gruppe wählen …</option>
                  <option
                    v-for="principal in principals.filter(entry => !entry.archived)"
                    :key="principal.id"
                    :value="principal.id"
                  >
                    {{ principal.name }}
                  </option>
                </select>
                <select v-model="contextPrincipalRole" class="form-select settings-role-select">
                  <option value="responsible">verantwortlich</option>
                  <option value="member">Mitglied</option>
                  <option value="owner">Owner</option>
                  <option value="viewer">darf sehen</option>
                </select>
                <button
                  class="btn btn-outline-primary"
                  type="button"
                  :disabled="!contextPrincipalId"
                  @click="addContextPrincipal"
                >
                  +
                </button>
              </div>
            </div>
          </template>
          <div v-else class="card-body text-secondary">
            Links einen Context auswählen.
          </div>
        </div>
      </div>
    </div>

    <div class="settings-section border-top">
      <div class="d-flex align-items-center justify-content-between mb-3">
        <div>
          <h5 class="mb-1">Personen und Gruppen</h5>
          <div class="text-secondary small">
            Fachliche Identität bleibt lokal; externe Login-/Gruppen-Identitäten sind optionale Bindungen.
          </div>
        </div>
        <label class="form-check form-switch mb-0">
          <input
            v-model="showArchivedPrincipals"
            class="form-check-input"
            type="checkbox"
          />
          <span class="form-check-label small">Archivierte anzeigen</span>
        </label>
      </div>

      <div class="settings-master-detail">
        <div class="card">
          <div class="card-header">Person / Gruppe</div>
          <div class="card-body border-bottom">
            <div class="input-group input-group-sm">
              <select v-model="principalKind" class="form-select settings-kind-select">
                <option value="person">Person</option>
                <option value="group">Gruppe</option>
              </select>
              <input
                v-model="principalName"
                class="form-control"
                placeholder="Name"
                @keyup.enter="addPrincipal"
              />
              <button class="btn btn-primary" type="button" @click="addPrincipal">+</button>
            </div>
          </div>

          <div class="card-body settings-master-list">
            <div class="settings-group-heading">Personen</div>
            <button
              v-for="principal in persons"
              :key="principal.id"
              type="button"
              class="settings-master-row"
              :class="{
                selected: selectedPrincipalId === principal.id,
                archived: principal.archived,
              }"
              @click="emit('selectPrincipal', principal.id)"
            >
              <span class="text-truncate">{{ principal.name }}</span>
              <i
                v-if="principal.external_bindings.length"
                class="bi bi-link-45deg"
                title="extern gebunden"
              />
              <span v-if="principal.archived" class="badge text-bg-secondary">archiviert</span>
            </button>

            <div class="settings-group-heading mt-3">Gruppen</div>
            <button
              v-for="principal in groups"
              :key="principal.id"
              type="button"
              class="settings-master-row"
              :class="{
                selected: selectedPrincipalId === principal.id,
                archived: principal.archived,
              }"
              @click="emit('selectPrincipal', principal.id)"
            >
              <span class="text-truncate">{{ principal.name }}</span>
              <i
                v-if="principal.external_bindings.length"
                class="bi bi-link-45deg"
                title="extern gebunden"
              />
              <span v-if="principal.archived" class="badge text-bg-secondary">archiviert</span>
            </button>
          </div>
        </div>

        <div class="card">
          <template v-if="selectedPrincipal">
            <div class="card-header d-flex align-items-center gap-2">
              <strong class="flex-grow-1">{{ selectedPrincipal.name }}</strong>
              <span class="badge text-bg-light border">
                {{ selectedPrincipal.kind === 'group' ? 'Gruppe' : 'Person' }}
              </span>
              <span v-if="selectedPrincipal.archived" class="badge text-bg-secondary">
                archiviert
              </span>
            </div>

            <div class="card-body border-bottom">
              <div class="row g-2">
                <div class="col-md-8">
                  <label class="form-label">Name</label>
                  <input v-model="principalDraft.name" class="form-control" />
                </div>
                <div class="col-md-4 d-flex align-items-end gap-1">
                  <button class="btn btn-primary" type="button" @click="savePrincipal">
                    Speichern
                  </button>
                  <button
                    class="btn"
                    :class="selectedPrincipal.archived ? 'btn-outline-success' : 'btn-outline-danger'"
                    type="button"
                    @click="togglePrincipalArchive"
                  >
                    {{ selectedPrincipal.archived ? 'Reaktivieren' : 'Archivieren' }}
                  </button>
                </div>
                <div class="col-12">
                  <label class="form-label">Beschreibung</label>
                  <textarea v-model="principalDraft.description" class="form-control" rows="2" />
                </div>
              </div>
            </div>

            <div class="card-body border-bottom">
              <div class="settings-detail-heading">Gruppenmitgliedschaft</div>
              <div class="list-group list-group-flush mb-2">
                <div
                  v-for="relation in selectedMemberships"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <span class="text-secondary small">Mitglied von</span>
                  <span class="flex-grow-1">{{ principalNameById(relation.to_principal_id) }}</span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    @click="emit('unlinkPrincipal', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
              </div>
              <div class="input-group input-group-sm">
                <select v-model="membershipGroupId" class="form-select">
                  <option value="">Gruppe hinzufügen …</option>
                  <option
                    v-for="group in activeGroups.filter(entry => entry.id !== selectedPrincipalId)"
                    :key="group.id"
                    :value="group.id"
                  >
                    {{ group.name }}
                  </option>
                </select>
                <button
                  class="btn btn-outline-primary"
                  type="button"
                  :disabled="!membershipGroupId"
                  @click="addMembership"
                >
                  +
                </button>
              </div>

              <template v-if="selectedPrincipal.kind === 'group' && selectedMembers.length">
                <div class="settings-detail-heading mt-3">Direkte Mitglieder</div>
                <div class="small">
                  <span
                    v-for="relation in selectedMembers"
                    :key="relation.id"
                    class="badge text-bg-light border text-body me-1 mb-1"
                  >
                    {{ principalNameById(relation.from_principal_id) }}
                  </span>
                </div>
              </template>
            </div>

            <div class="card-body border-bottom">
              <div class="settings-detail-heading">Effektiver Principal-Graph</div>

              <template v-if="effectivePrincipal">
                <div v-if="selectedPrincipal.kind === 'person'" class="mb-3">
                  <div class="small text-secondary mb-1">Effektiv Mitglied in</div>
                  <div v-if="effectivePrincipal.ancestor_groups.length">
                    <span
                      v-for="group in effectivePrincipal.ancestor_groups"
                      :key="group.id"
                      class="badge text-bg-light border text-body me-1 mb-1"
                    >
                      {{ group.name }}
                    </span>
                  </div>
                  <div v-else class="small text-secondary">
                    Keine übergeordneten Gruppen.
                  </div>
                </div>

                <div v-else class="mb-3">
                  <div class="small text-secondary mb-1">Effektive Mitglieder</div>
                  <div v-if="effectivePrincipal.descendant_members.length">
                    <span
                      v-for="member in effectivePrincipal.descendant_members"
                      :key="member.id"
                      class="badge text-bg-light border text-body me-1 mb-1"
                    >
                      {{ member.name }}
                      <span class="text-secondary">
                        · {{ member.kind === 'group' ? 'Gruppe' : 'Person' }}
                      </span>
                    </span>
                  </div>
                  <div v-else class="small text-secondary">
                    Keine direkten oder indirekten Mitglieder.
                  </div>
                </div>

                <div class="small text-secondary mb-1">Effektive Context-Rollen</div>
                <div
                  v-if="effectivePrincipal.context_roles.length"
                  class="list-group list-group-flush"
                >
                  <div
                    v-for="role in effectivePrincipal.context_roles"
                    :key="`${role.context_id}:${role.relation_type}:${role.via_principal_id}`"
                    class="list-group-item px-0 py-1 d-flex align-items-center gap-2"
                  >
                    <span class="badge text-bg-light border">{{ role.relation_type }}</span>
                    <span class="flex-grow-1">{{ role.context_name }}</span>
                    <span
                      v-if="role.inherited"
                      class="badge text-bg-info"
                      :title="`Geerbt über ${role.via_principal_name}`"
                    >
                      geerbt via {{ role.via_principal_name }}
                    </span>
                    <span v-else class="badge text-bg-secondary">direkt</span>
                  </div>
                </div>
                <div v-else class="small text-secondary">
                  Keine Context-Rollen.
                </div>

                <div class="form-text mt-2">
                  Vererbt werden nur <code>member</code> und <code>viewer</code>.
                  <code>responsible</code> und <code>owner</code> bleiben explizit.
                </div>
              </template>
            </div>

            <div class="card-body">
              <div class="settings-detail-heading">Externe Identity-Bindings</div>
              <div class="list-group list-group-flush mb-3">
                <div
                  v-for="binding in selectedPrincipal.external_bindings"
                  :key="binding.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <span class="badge text-bg-light border">{{ binding.provider }}</span>
                  <div class="flex-grow-1 min-w-0">
                    <div class="text-truncate">{{ binding.display_name || binding.username || binding.external_id }}</div>
                    <div class="small text-secondary text-truncate">
                      {{ binding.external_kind }} · {{ binding.external_id }}
                    </div>
                  </div>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    title="Externe Bindung lösen"
                    @click="emit('unbindExternal', binding.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
                <div
                  v-if="!selectedPrincipal.external_bindings.length"
                  class="small text-secondary py-1"
                >
                  Keine externe Identität gebunden.
                </div>
              </div>

              <div class="row g-2">
                <div class="col-md-3">
                  <input
                    v-model="externalProvider"
                    class="form-control form-control-sm"
                    placeholder="Provider"
                  />
                </div>
                <div class="col-md-4">
                  <input
                    v-model="externalId"
                    class="form-control form-control-sm"
                    placeholder="External ID / subject"
                  />
                </div>
                <div class="col-md-2">
                  <input
                    v-model="externalUsername"
                    class="form-control form-control-sm"
                    placeholder="Username"
                  />
                </div>
                <div class="col-md-3">
                  <div class="input-group input-group-sm">
                    <input
                      v-model="externalDisplayName"
                      class="form-control"
                      placeholder="Anzeigename"
                    />
                    <button
                      class="btn btn-outline-primary"
                      type="button"
                      :disabled="!externalProvider.trim() || !externalId.trim()"
                      @click="addExternalBinding"
                    >
                      Binden
                    </button>
                  </div>
                </div>
              </div>
              <div class="form-text">
                {{ selectedPrincipal.kind === 'person' ? 'Person → externer User' : 'Gruppe → externe Gruppe' }}.
                Lokale Verwaltung bleibt unabhängig davon möglich.
              </div>
            </div>
          </template>
          <div v-else class="card-body text-secondary">
            Links eine Person oder Gruppe auswählen.
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
