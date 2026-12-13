<script setup lang="ts">
import { ref } from 'vue'
import type { BulkItemAction, Context, Item, Principal, Tag } from '../types'

defineProps<{
  count: number
  contexts: Context[]
  tags: Tag[]
  principals: Principal[]
  sprintLocked?: boolean
}>()

const emit = defineEmits<{
  apply: [payload: Partial<Omit<BulkItemAction, 'item_ids'>>]
  bundle: []
  selectAll: []
  clear: []
}>()

const contextId = ref('')
const tagId = ref('')
const principalId = ref('')
const principalRole = ref('responsible')
const itemType = ref<Item['type'] | ''>('')
const itemState = ref<Item['state'] | ''>('')
const sprintKind = ref<'focus' | 'optional'>('focus')

function applyContext(operation: 'add' | 'remove') {
  if (!contextId.value) return
  emit('apply', {
    [operation === 'add' ? 'add_context_ids' : 'remove_context_ids']: [
      contextId.value,
    ],
  })
}

function applyTag(operation: 'add' | 'remove') {
  if (!tagId.value) return
  emit('apply', {
    [operation === 'add' ? 'add_tag_ids' : 'remove_tag_ids']: [tagId.value],
  })
}

function applyPrincipal(operation: 'add' | 'remove') {
  if (!principalId.value || !principalRole.value) return
  emit('apply', {
    principal_mutations: [
      {
        principal_id: principalId.value,
        relation_type: principalRole.value,
        operation,
      },
    ],
  })
}

function applyType() {
  if (!itemType.value) return
  emit('apply', { type: itemType.value })
}

function applyState() {
  if (!itemState.value) return
  emit('apply', { state: itemState.value })
}

function applySprint(included: boolean) {
  emit('apply', {
    sprint: {
      included,
      kind: sprintKind.value,
    },
  })
}
</script>

<template>
  <div class="bulk-action-panel border-bottom">
    <div class="bulk-action-summary">
      <strong>{{ count }} markiert</strong>
      <button class="btn btn-sm btn-link" type="button" @click="emit('selectAll')">
        Alle sichtbaren
      </button>
      <button class="btn btn-sm btn-link" type="button" @click="emit('clear')">
        Auswahl löschen
      </button>
      <button
        class="btn btn-sm btn-primary ms-auto"
        type="button"
        :disabled="count < 2"
        @click="emit('bundle')"
      >
        <i class="bi bi-collection me-1" />
        Paket bilden
      </button>
    </div>

    <div class="bulk-action-grid">
      <div class="bulk-action-group">
        <label class="bulk-action-label">Context</label>
        <div class="input-group input-group-sm">
          <select v-model="contextId" class="form-select">
            <option value="">wählen …</option>
            <optgroup label="Organisation">
              <option
                v-for="context in contexts.filter(entry => entry.kind === 'organisation')"
                :key="context.id"
                :value="context.id"
              >
                {{ context.name }}
              </option>
            </optgroup>
            <optgroup label="Funktion">
              <option
                v-for="context in contexts.filter(entry => entry.kind === 'function')"
                :key="context.id"
                :value="context.id"
              >
                {{ context.name }}
              </option>
            </optgroup>
            <optgroup label="Thema">
              <option
                v-for="context in contexts.filter(entry => entry.kind === 'topic')"
                :key="context.id"
                :value="context.id"
              >
                {{ context.name }}
              </option>
            </optgroup>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            title="Hinzufügen"
            :disabled="!contextId"
            @click="applyContext('add')"
          >
            +
          </button>
          <button
            class="btn btn-outline-secondary"
            type="button"
            title="Entfernen"
            :disabled="!contextId"
            @click="applyContext('remove')"
          >
            −
          </button>
        </div>
      </div>

      <div class="bulk-action-group">
        <label class="bulk-action-label">Person / Gruppe</label>
        <div class="input-group input-group-sm">
          <select v-model="principalId" class="form-select">
            <option value="">wählen …</option>
            <option v-for="principal in principals" :key="principal.id" :value="principal.id">
              {{ principal.name }}
            </option>
          </select>
          <select v-model="principalRole" class="form-select bulk-role-select">
            <option value="requester">Auftraggeber</option>
            <option value="responsible">verantwortlich</option>
            <option value="delegated_to">delegiert</option>
            <option value="waiting_for">wartet auf</option>
            <option value="blocked_by">blockiert durch</option>
            <option value="participant">beteiligt</option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            title="Zuordnen"
            :disabled="!principalId"
            @click="applyPrincipal('add')"
          >
            +
          </button>
          <button
            class="btn btn-outline-secondary"
            type="button"
            title="Zuordnung entfernen"
            :disabled="!principalId"
            @click="applyPrincipal('remove')"
          >
            −
          </button>
        </div>
      </div>

      <div class="bulk-action-group">
        <label class="bulk-action-label">Tag</label>
        <div class="input-group input-group-sm">
          <select v-model="tagId" class="form-select">
            <option value="">wählen …</option>
            <option v-for="tag in tags" :key="tag.id" :value="tag.id">
              {{ tag.name }}
            </option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            title="Hinzufügen"
            :disabled="!tagId"
            @click="applyTag('add')"
          >
            +
          </button>
          <button
            class="btn btn-outline-secondary"
            type="button"
            title="Entfernen"
            :disabled="!tagId"
            @click="applyTag('remove')"
          >
            −
          </button>
        </div>
      </div>

      <div class="bulk-action-group">
        <label class="bulk-action-label">Typ</label>
        <div class="input-group input-group-sm">
          <select v-model="itemType" class="form-select">
            <option value="">wählen …</option>
            <option value="idea">Idee</option>
            <option value="action">Aktion</option>
            <option value="commitment">Verbindlich</option>
            <option value="process">Vorgang</option>
            <option value="waiting">Warten</option>
            <option value="reference">Referenz</option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            :disabled="!itemType"
            @click="applyType"
          >
            Setzen
          </button>
        </div>
      </div>

      <div class="bulk-action-group">
        <label class="bulk-action-label">Status</label>
        <div class="input-group input-group-sm">
          <select v-model="itemState" class="form-select">
            <option value="">wählen …</option>
            <option value="open">Offen</option>
            <option value="active">In Bearbeitung</option>
            <option value="done">Erledigt</option>
            <option value="cancelled">Verworfen</option>
            <option value="archived">Archiviert</option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            :disabled="!itemState"
            @click="applyState"
          >
            Setzen
          </button>
        </div>
      </div>

      <div class="bulk-action-group">
        <label class="bulk-action-label">Sprint</label>
        <div class="input-group input-group-sm">
          <select v-model="sprintKind" class="form-select">
            <option value="focus">Fokus</option>
            <option value="optional">Optional</option>
          </select>
          <button
            class="btn btn-outline-primary"
            type="button"
            title="In Sprint aufnehmen"
            :disabled="sprintLocked"
            @click="applySprint(true)"
          >
            +
          </button>
          <button
            class="btn btn-outline-secondary"
            type="button"
            title="Aus Sprint entfernen"
            :disabled="sprintLocked"
            @click="applySprint(false)"
          >
            −
          </button>
        </div>
      </div>
    </div>

    <div class="bulk-shortcuts">
      Tastatur: <kbd>C</kbd>/<kbd>N</kbd> erfassen · <kbd>I</kbd> Inbox ·
      <kbd>R</kbd> Review · <kbd>A</kbd> alle · <kbd>X</kbd> markieren ·
      <kbd>J</kbd>/<kbd>K</kbd> navigieren · <kbd>Esc</kbd> Auswahl löschen
    </div>
  </div>
</template>
