<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from './api'
import type { Item, ItemRelations, Lookups, TreeNode } from './types'
import ImpTreeNode from './components/TreeNode.vue'
import NewItemForm from './components/NewItemForm.vue'
import ItemList from './components/ItemList.vue'
import ItemDetail from './components/ItemDetail.vue'

function localIsoDate(offsetDays = 0) {
  const value = new Date()
  value.setDate(value.getDate() + offsetDays)
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

const sprintDate = ref(localIsoDate())
const tree = ref<TreeNode[]>([])
const items = ref<Item[]>([])
const lookups = ref<Lookups>({ organisations: [], functions: [], topics: [], tags: [] })
const selectedNode = ref<TreeNode | null>(null)
const selectedItem = ref<Item | null>(null)
const selectedRelations = ref<ItemRelations>({ incoming: [], outgoing: [] })
const markedIds = ref<string[]>([])
const assignMode = ref(false)
const loading = ref(false)
const error = ref('')
const sprintMessage = ref('')
const sprintMode = computed(() => selectedNode.value?.id === 'view:sprint')

async function refreshTree() {
  tree.value = await api.tree(sprintDate.value)
}

async function refreshLookups() {
  lookups.value = await api.lookups()
}

async function loadRelations(itemId: string) {
  selectedRelations.value = await api.itemRelations(itemId)
}

async function selectItem(item: Item) {
  selectedItem.value = item
  await loadRelations(item.id)
}

async function openRelated(itemId: string) {
  const item = await api.item(itemId, sprintDate.value)
  await selectItem(item)
}

async function loadItems(filters: Record<string, string | boolean> = selectedNode.value?.filters || {}) {
  loading.value = true
  try {
    items.value = await api.items({ ...filters, sprint_date: sprintDate.value })
    if (selectedItem.value) {
      const refreshed = items.value.find(item => item.id === selectedItem.value?.id)
      if (refreshed) selectedItem.value = refreshed
    }
  } finally {
    loading.value = false
  }
}

async function init() {
  error.value = ''
  try {
    await Promise.all([refreshTree(), refreshLookups()])
    const root = tree.value[0]
    const inbox = root?.children.find(node => node.id === 'view:inbox')
    selectedNode.value = inbox || root || null
    await loadItems()
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  }
}

async function selectNode(node: TreeNode) {
  assignMode.value = false
  markedIds.value = []
  selectedNode.value = node
  selectedItem.value = null
  selectedRelations.value = { incoming: [], outgoing: [] }
  await loadItems(node.filters)
}

function assignable(node: TreeNode) {
  return ['organisation', 'function', 'topic'].includes(node.kind)
}

async function assignSelectedItemToNode(node: TreeNode) {
  if (!selectedItem.value || !assignable(node)) return

  const item = selectedItem.value
  const organisationIds = new Set(item.organisations.map(entry => entry.id))
  const functionIds = new Set(item.functions.map(entry => entry.id))
  const topicIds = new Set(item.topics.map(entry => entry.id))

  if (typeof node.filters.organisation_id === 'string') {
    organisationIds.add(node.filters.organisation_id)
  }
  if (typeof node.filters.function_id === 'string') {
    functionIds.add(node.filters.function_id)
  }
  if (typeof node.filters.topic_id === 'string') {
    topicIds.add(node.filters.topic_id)
  }

  selectedItem.value = await api.updateItem(item.id, {
    organisation_ids: [...organisationIds],
    function_ids: [...functionIds],
    topic_ids: [...topicIds],
  }, sprintDate.value)

  assignMode.value = false
  selectedNode.value = node
  await refreshTree()
  await loadItems(node.filters)
}

async function handleTreeNode(node: TreeNode) {
  if (assignMode.value && selectedItem.value) {
    if (assignable(node)) {
      await assignSelectedItemToNode(node)
    }
    return
  }
  await selectNode(node)
}

async function createItem(title: string) {
  const item = await api.createItem(title)
  await Promise.all([refreshTree(), loadItems()])
  await selectItem(item)
}

async function saveItem(payload: Record<string, unknown>) {
  if (!selectedItem.value) return
  selectedItem.value = await api.updateItem(selectedItem.value.id, payload, sprintDate.value)
  await Promise.all([refreshTree(), loadItems(), loadRelations(selectedItem.value.id)])
}

async function setSprint(included: boolean, kind: string) {
  if (!selectedItem.value) return
  selectedItem.value = await api.setSprint(selectedItem.value.id, included, kind, sprintDate.value)
  await Promise.all([refreshTree(), loadItems()])
}

async function createLookup(kind: keyof Lookups, name: string) {
  const value = name.trim()
  if (!value) return

  const created = await api.createLookup(kind, value)
  await refreshLookups()

  if (selectedItem.value) {
    const payloadKeys: Record<keyof Lookups, string> = {
      organisations: 'organisation_ids',
      functions: 'function_ids',
      topics: 'topic_ids',
      tags: 'tag_ids',
    }
    const currentIds = selectedItem.value[kind].map(entry => entry.id)
    selectedItem.value = await api.updateItem(selectedItem.value.id, {
      [payloadKeys[kind]]: [...new Set([...currentIds, created.id])],
    }, sprintDate.value)
  }

  await Promise.all([refreshTree(), loadItems()])
}

async function quickCreate(kind: 'organisations' | 'functions' | 'topics', label: string) {
  const name = window.prompt(`Neu: ${label}`)?.trim()
  if (!name) return

  const created = await api.createLookup(kind, name)

  if (kind === 'functions') {
    const organisationId =
      typeof selectedNode.value?.filters.organisation_id === 'string'
        ? selectedNode.value.filters.organisation_id
        : lookups.value.organisations.find(entry => entry.slug === 'sonstige')?.id

    if (organisationId) {
      await api.linkOrganisationFunction(organisationId, created.id)
    }
  }

  if (kind === 'topics') {
    const functionId =
      typeof selectedNode.value?.filters.function_id === 'string'
        ? selectedNode.value.filters.function_id
        : lookups.value.functions.find(entry => entry.slug === 'sonstige')?.id

    if (functionId) {
      await api.linkFunctionTopic(functionId, created.id)
    }
  }

  await Promise.all([refreshLookups(), refreshTree()])
}

async function renameTag(id: string, name: string) {
  await api.renameLookup('tags', id, name)
  await Promise.all([refreshLookups(), refreshTree(), loadItems()])
}

function markItem(id: string, checked: boolean) {
  const ids = new Set(markedIds.value)
  if (checked) ids.add(id)
  else ids.delete(id)
  markedIds.value = [...ids]
}

async function createBundle() {
  if (markedIds.value.length < 2) return
  const title = window.prompt('Name des neuen Pakets / Vorgangs')?.trim()
  if (!title) return

  const bundle = await api.createBundle(title, markedIds.value)
  markedIds.value = []
  await Promise.all([refreshTree(), loadItems()])
  await selectItem(bundle)
}

async function createChild(title: string, type: 'action' | 'process') {
  if (!selectedItem.value) return
  const parentId = selectedItem.value.id
  await api.createChild(parentId, title, type)
  await Promise.all([refreshTree(), loadItems(), loadRelations(parentId)])
}

async function carryOverSprint() {
  const result = await api.carryOverSprint(sprintDate.value)
  sprintMessage.value =
    result.copied > 0
      ? `${result.copied} offene Punkte aus dem vorherigen Sprint übernommen.`
      : 'Keine offenen Punkte aus einem vorherigen Sprint zu übernehmen.'
  await Promise.all([refreshTree(), loadItems()])
}

async function setPlanningDate(value: string) {
  if (!value) return
  sprintDate.value = value
  sprintMessage.value = ''
  await refreshTree()

  if (sprintMode.value) {
    const sprintNode = tree.value[0]?.children.find(node => node.id === 'view:sprint')
    if (sprintNode) selectedNode.value = sprintNode
    await loadItems(sprintNode?.filters || { sprint: true })
  } else {
    await loadItems()
  }

  if (selectedItem.value) {
    selectedItem.value = await api.item(selectedItem.value.id, sprintDate.value)
  }
}

async function moveSprintItem(itemId: string, direction: -1 | 1) {
  const item = items.value.find(entry => entry.id === itemId)
  if (!item) return

  const sameKind = items.value.filter(entry => entry.sprint_kind === item.sprint_kind)
  const currentIndex = sameKind.findIndex(entry => entry.id === itemId)
  const targetIndex = currentIndex + direction
  if (currentIndex < 0 || targetIndex < 0 || targetIndex >= sameKind.length) return

  const reorderedGroup = [...sameKind]
  const [moved] = reorderedGroup.splice(currentIndex, 1)
  reorderedGroup.splice(targetIndex, 0, moved)

  const focus = item.sprint_kind === 'focus'
    ? reorderedGroup
    : items.value.filter(entry => entry.sprint_kind === 'focus')
  const optional = item.sprint_kind === 'optional'
    ? reorderedGroup
    : items.value.filter(entry => entry.sprint_kind === 'optional')

  await api.setSprintOrder([...focus, ...optional].map(entry => entry.id), sprintDate.value)
  await loadItems()
}

init()
</script>

<template>
  <div class="app-shell">
    <header class="topbar border-bottom">
      <div>
        <span class="brand">IMP</span>
        <span class="text-secondary ms-2">Integrated Management Plane</span>
      </div>
      <span class="badge text-bg-light border">PoC</span>
    </header>

    <div class="capture-row border-bottom">
      <NewItemForm @create="createItem" />
    </div>

    <div v-if="error" class="alert alert-danger m-3">{{ error }}</div>

    <main class="workspace">
      <aside class="tree-pane border-end">
        <div class="pane-heading d-flex align-items-center justify-content-between gap-2">
          <span>Navigation</span>
          <button
            class="btn btn-sm"
            :class="assignMode ? 'btn-primary' : 'btn-outline-secondary'"
            :disabled="!selectedItem"
            type="button"
            title="Ausgewähltes Item per Baumklick zuordnen"
            @click="assignMode = !assignMode"
          >
            <i class="bi bi-diagram-3" />
            Zuordnen
          </button>
        </div>

        <div class="structure-actions border-bottom">
          <button class="btn btn-sm btn-outline-secondary" type="button" @click="quickCreate('organisations', 'Organisation')">
            + Organisation
          </button>
          <button class="btn btn-sm btn-outline-secondary" type="button" @click="quickCreate('functions', 'Funktion')">
            + Funktion
          </button>
          <button class="btn btn-sm btn-outline-secondary" type="button" @click="quickCreate('topics', 'Thema')">
            + Thema
          </button>
        </div>

        <div v-if="assignMode && selectedItem" class="assign-hint">
          <strong>{{ selectedItem.title }}</strong>
          <div>Organisation, Funktion oder Thema im Baum anklicken.</div>
        </div>

        <ImpTreeNode
          v-for="node in tree"
          :key="node.id"
          :node="node"
          :selected-id="selectedNode?.id"
          :level="0"
          @select="handleTreeNode"
        />
      </aside>

      <section class="list-pane border-end">
        <div class="pane-heading d-flex justify-content-between">
          <span>{{ selectedNode?.text || 'Alle' }}</span>
          <span class="text-secondary">{{ items.length }}</span>
        </div>

        <div v-if="sprintMode" class="sprint-planner border-bottom">
          <div class="d-flex align-items-center gap-2 flex-wrap">
            <strong>Tagesplanung</strong>
            <input
              :value="sprintDate"
              type="date"
              class="form-control form-control-sm sprint-date-input"
              aria-label="Sprintdatum"
              @change="setPlanningDate(($event.target as HTMLInputElement).value)"
            />
            <button class="btn btn-sm btn-outline-secondary" type="button" @click="setPlanningDate(localIsoDate())">
              Heute
            </button>
            <button class="btn btn-sm btn-outline-secondary" type="button" @click="setPlanningDate(localIsoDate(1))">
              Morgen
            </button>
            <span class="small text-secondary">Fokus zuerst, Optional danach</span>
          </div>
          <div class="d-flex align-items-center gap-2 ms-auto">
            <span v-if="sprintMessage" class="small text-secondary">{{ sprintMessage }}</span>
            <button class="btn btn-sm btn-outline-primary" type="button" @click="carryOverSprint">
              <i class="bi bi-arrow-repeat" />
              Offene vom letzten Sprint übernehmen
            </button>
          </div>
        </div>

        <div v-if="markedIds.length" class="selection-toolbar border-bottom">
          <span>{{ markedIds.length }} markiert</span>
          <div class="ms-auto d-flex gap-1">
            <button
              class="btn btn-sm btn-primary"
              type="button"
              :disabled="markedIds.length < 2"
              @click="createBundle"
            >
              <i class="bi bi-collection" />
              Paket bilden
            </button>
            <button class="btn btn-sm btn-outline-secondary" type="button" @click="markedIds = []">
              Auswahl löschen
            </button>
          </div>
        </div>

        <div v-if="loading" class="p-3 text-secondary">Lade …</div>
        <ItemList
          v-else
          :items="items"
          :selected-id="selectedItem?.id"
          :marked-ids="markedIds"
          :sprint-mode="sprintMode"
          @select="selectItem"
          @mark="markItem"
          @move="moveSprintItem"
        />
      </section>

      <section class="detail-pane">
        <ItemDetail
          v-if="selectedItem"
          :item="selectedItem"
          :lookups="lookups"
          :relations="selectedRelations"
          @save="saveItem"
          @sprint="setSprint"
          @create-lookup="createLookup"
          @rename-tag="renameTag"
          @create-child="createChild"
          @open-related="openRelated"
        />
        <div v-else class="empty-detail">
          <i class="bi bi-card-text fs-1 text-secondary" />
          <div>Item auswählen, um Details zu bearbeiten.</div>
        </div>
      </section>
    </main>
  </div>
</template>
