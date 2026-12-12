<script setup lang="ts">
import { computed, ref } from 'vue'
import type {
  Context,
  ContextPrincipalRelation,
  ContextRelation,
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
}>()

const emit = defineEmits<{
  createContext: [kind: Context['kind'], name: string]
  linkContext: [parentId: string, childId: string]
  unlinkContext: [relationId: string]
  selectContext: [contextId: string]
  createPrincipal: [kind: Principal['kind'], name: string]
  linkPrincipal: [fromId: string, toId: string, relationType: string]
  unlinkPrincipal: [relationId: string]
  linkContextPrincipal: [contextId: string, principalId: string, relationType: string]
  unlinkContextPrincipal: [relationId: string]
}>()

const contextKind = ref<Context['kind']>('organisation')
const contextName = ref('')
const parentContextId = ref('')
const childContextId = ref('')

const principalKind = ref<Principal['kind']>('person')
const principalName = ref('')
const memberId = ref('')
const groupId = ref('')

const contextPrincipalId = ref('')
const contextPrincipalRole = ref('responsible')

const selectedContext = computed(
  () => props.contexts.find(entry => entry.id === props.selectedContextId) || null,
)

const contextsByKind = computed(() => ({
  organisation: props.contexts.filter(entry => entry.kind === 'organisation'),
  function: props.contexts.filter(entry => entry.kind === 'function'),
  topic: props.contexts.filter(entry => entry.kind === 'topic'),
}))

const contextKinds: Array<{ key: Context['kind']; label: string }> = [
  { key: 'organisation', label: 'Organisationen' },
  { key: 'function', label: 'Funktionen' },
  { key: 'topic', label: 'Themen' },
]

const persons = computed(() => props.principals.filter(entry => entry.kind === 'person'))
const groups = computed(() => props.principals.filter(entry => entry.kind === 'group'))

function contextNameById(id: string) {
  return props.contexts.find(entry => entry.id === id)?.name || id
}

function principalNameById(id: string) {
  return props.principals.find(entry => entry.id === id)?.name || id
}

function addContext() {
  const name = contextName.value.trim()
  if (!name) return
  emit('createContext', contextKind.value, name)
  contextName.value = ''
}

function addContextRelation() {
  if (!parentContextId.value || !childContextId.value) return
  emit('linkContext', parentContextId.value, childContextId.value)
}

function addPrincipal() {
  const name = principalName.value.trim()
  if (!name) return
  emit('createPrincipal', principalKind.value, name)
  principalName.value = ''
}

function addMembership() {
  if (!memberId.value || !groupId.value) return
  emit('linkPrincipal', memberId.value, groupId.value, 'member_of')
}

function addContextPrincipal() {
  if (!props.selectedContextId || !contextPrincipalId.value) return
  emit(
    'linkContextPrincipal',
    props.selectedContextId,
    contextPrincipalId.value,
    contextPrincipalRole.value,
  )
}
</script>

<template>
  <div class="settings-page">
    <div class="settings-section">
      <div class="d-flex align-items-center justify-content-between mb-3">
        <div>
          <h5 class="mb-1">Kontextstruktur</h5>
          <div class="text-secondary small">
            Organisation, Funktion und Thema sind Context-Knoten mit typisierten Kanten.
          </div>
        </div>
      </div>

      <div class="row g-3">
        <div class="col-xl-4">
          <div class="card h-100">
            <div class="card-header">Context anlegen</div>
            <div class="card-body">
              <div class="input-group">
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

              <div class="mt-3">
                <div
                  v-for="kind in contextKinds"
                  :key="kind.key"
                  class="mb-3"
                >
                  <div class="small text-uppercase text-secondary fw-semibold mb-1">
                    {{ kind.label }}
                  </div>
                  <div class="d-flex flex-wrap gap-1">
                    <button
                      v-for="context in contextsByKind[kind.key]"
                      :key="context.id"
                      type="button"
                      class="btn btn-sm"
                      :class="selectedContextId === context.id ? 'btn-primary' : 'btn-outline-secondary'"
                      @click="emit('selectContext', context.id)"
                    >
                      {{ context.name }}
                      <span v-if="context.is_fallback" class="ms-1">· Sonstige</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="col-xl-4">
          <div class="card h-100">
            <div class="card-header">Context-Kante</div>
            <div class="card-body">
              <label class="form-label">Elternknoten</label>
              <select v-model="parentContextId" class="form-select mb-2">
                <option value="">– wählen –</option>
                <option v-for="context in contexts" :key="context.id" :value="context.id">
                  {{ context.name }} · {{ context.kind }}
                </option>
              </select>

              <label class="form-label">Kindknoten</label>
              <select v-model="childContextId" class="form-select mb-2">
                <option value="">– wählen –</option>
                <option v-for="context in contexts" :key="context.id" :value="context.id">
                  {{ context.name }} · {{ context.kind }}
                </option>
              </select>

              <button
                class="btn btn-outline-primary"
                type="button"
                :disabled="!parentContextId || !childContextId"
                @click="addContextRelation"
              >
                contains-Kante anlegen
              </button>

              <div class="list-group list-group-flush mt-3">
                <div
                  v-for="relation in contextRelations"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <span class="flex-grow-1">
                    {{ contextNameById(relation.parent_id) }}
                    <i class="bi bi-arrow-right mx-1" />
                    {{ contextNameById(relation.child_id) }}
                  </span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    title="Kante entfernen"
                    @click="emit('unlinkContext', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="col-xl-4">
          <div class="card h-100">
            <div class="card-header">
              Context ↔ Person/Gruppe
            </div>
            <div class="card-body">
              <div v-if="selectedContext">
                <div class="fw-semibold mb-2">{{ selectedContext.name }}</div>
                <div class="input-group mb-3">
                  <select v-model="contextPrincipalId" class="form-select">
                    <option value="">Person / Gruppe</option>
                    <option v-for="principal in principals" :key="principal.id" :value="principal.id">
                      {{ principal.name }} · {{ principal.kind === 'group' ? 'Gruppe' : 'Person' }}
                    </option>
                  </select>
                  <select v-model="contextPrincipalRole" class="form-select">
                    <option value="responsible">verantwortlich</option>
                    <option value="member">Mitglied</option>
                    <option value="owner">Owner</option>
                    <option value="viewer">darf sehen</option>
                  </select>
                  <button class="btn btn-outline-primary" type="button" @click="addContextPrincipal">
                    +
                  </button>
                </div>

                <div class="list-group list-group-flush">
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
              </div>
              <div v-else class="text-secondary">
                Links einen Context auswählen.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="settings-section border-top">
      <div class="mb-3">
        <h5 class="mb-1">Personen und Gruppen</h5>
        <div class="text-secondary small">
          Lokal verwaltet; eine Keycloak-Bindung ist optional und macht aus der Person kein anderes Objekt.
        </div>
      </div>

      <div class="row g-3">
        <div class="col-xl-5">
          <div class="card h-100">
            <div class="card-header">Principal anlegen</div>
            <div class="card-body">
              <div class="input-group mb-3">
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

              <div class="small text-uppercase text-secondary fw-semibold mb-1">Personen</div>
              <div class="d-flex flex-wrap gap-1 mb-3">
                <span v-for="principal in persons" :key="principal.id" class="badge text-bg-light border text-body">
                  {{ principal.name }}
                  <i v-if="principal.external_bindings.length" class="bi bi-link-45deg ms-1" title="extern gebunden" />
                </span>
              </div>

              <div class="small text-uppercase text-secondary fw-semibold mb-1">Gruppen</div>
              <div class="d-flex flex-wrap gap-1">
                <span v-for="principal in groups" :key="principal.id" class="badge text-bg-light border text-body">
                  {{ principal.name }}
                  <i v-if="principal.external_bindings.length" class="bi bi-link-45deg ms-1" title="extern gebunden" />
                </span>
              </div>
            </div>
          </div>
        </div>

        <div class="col-xl-7">
          <div class="card h-100">
            <div class="card-header">Gruppenmitgliedschaft</div>
            <div class="card-body">
              <div class="input-group mb-3">
                <select v-model="memberId" class="form-select">
                  <option value="">Person oder Gruppe</option>
                  <option v-for="principal in principals" :key="principal.id" :value="principal.id">
                    {{ principal.name }} · {{ principal.kind === 'group' ? 'Gruppe' : 'Person' }}
                  </option>
                </select>
                <span class="input-group-text">ist Mitglied von</span>
                <select v-model="groupId" class="form-select">
                  <option value="">Gruppe</option>
                  <option v-for="group in groups" :key="group.id" :value="group.id">
                    {{ group.name }}
                  </option>
                </select>
                <button class="btn btn-outline-primary" type="button" @click="addMembership">
                  +
                </button>
              </div>

              <div class="list-group list-group-flush">
                <div
                  v-for="relation in principalRelations.filter(entry => entry.relation_type === 'member_of')"
                  :key="relation.id"
                  class="list-group-item px-0 d-flex align-items-center gap-2"
                >
                  <span class="flex-grow-1">
                    {{ principalNameById(relation.from_principal_id) }}
                    <span class="text-secondary mx-1">→ Mitglied von →</span>
                    {{ principalNameById(relation.to_principal_id) }}
                  </span>
                  <button
                    class="btn btn-sm btn-link text-danger"
                    type="button"
                    @click="emit('unlinkPrincipal', relation.id)"
                  >
                    <i class="bi bi-x-lg" />
                  </button>
                </div>
              </div>
              <div class="form-text">
                Gruppe → Gruppe ist erlaubt. Zyklische Verschachtelung wird vom Backend abgewiesen.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
