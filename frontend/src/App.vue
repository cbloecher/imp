<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from './api'
import type {
  BuildInfo,
  BulkItemAction,
  Context,
  ContextPrincipalRelation,
  ContextRelation,
  EffectivePrincipal,
  FacetFilters,
  Facets,
  Item,
  ItemEvent,
  ItemRelations,
  Principal,
  PrincipalRelation,
  SavedView,
  SavedViewDefinition,
  SprintReview,
  SprintSummary,
  Tag,
  TreeNode,
} from './types'
import ImpTreeNode from './components/TreeNode.vue'
import NewItemForm from './components/NewItemForm.vue'
import ItemList from './components/ItemList.vue'
import ItemDetail from './components/ItemDetail.vue'
import SettingsPanel from './components/SettingsPanel.vue'
import SprintReviewPanel from './components/SprintReviewPanel.vue'
import SearchFilterPanel from './components/SearchFilterPanel.vue'
import BulkActionPanel from './components/BulkActionPanel.vue'

function localIsoDate(offsetDays = 0) {
  const value = new Date()
  value.setDate(value.getDate() + offsetDays)
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

const mode = ref<'work' | 'settings'>('work')
const buildInfo = ref<BuildInfo>({ commit: 'dev', built_at: 'unknown' })
const captureForm = ref<{ focus: () => void } | null>(null)
const sprintDate = ref(localIsoDate())
const tree = ref<TreeNode[]>([])
const items = ref<Item[]>([])
const contexts = ref<Context[]>([])
const tags = ref<Tag[]>([])
const principals = ref<Principal[]>([])
const settingsContexts = ref<Context[]>([])
const settingsPrincipals = ref<Principal[]>([])
const contextRelations = ref<ContextRelation[]>([])
const principalRelations = ref<PrincipalRelation[]>([])
const selectedSettingsContextId = ref<string | null>(null)
const selectedSettingsPrincipalId = ref<string | null>(null)
const selectedEffectivePrincipal = ref<EffectivePrincipal | null>(null)
const contextPrincipalRelations = ref<ContextPrincipalRelation[]>([])
const settingsError = ref('')

const facetFilters = ref<FacetFilters>({
  q: '',
  context_ids: [],
  principal_ids: [],
  tag_ids: [],
  states: [],
  types: [],
})
const facetData = ref<Facets>({
  total: 0,
  contexts: [],
  principals: [],
  tags: [],
  states: [],
  types: [],
})
const savedViews = ref<SavedView[]>([])
const activeSavedViewId = ref<string | null>(null)

const selectedNode = ref<TreeNode | null>(null)
const selectedItem = ref<Item | null>(null)
const selectedHistory = ref<ItemEvent[]>([])
const selectedRelations = ref<ItemRelations>({ incoming: [], outgoing: [] })
const relationCandidates = ref<Item[]>([])
const markedIds = ref<string[]>([])
const assignMode = ref(false)
const loading = ref(false)
const error = ref('')
const sprintHistory = ref<SprintSummary[]>([])
const sprintReview = ref<SprintReview>({ candidates: [] })
const sprintMode = computed(
  () =>
    selectedNode.value?.id === 'view:sprint' ||
    selectedNode.value?.filters.sprint === true,
)
const currentSprintSummary = computed(
  () => sprintHistory.value.find(entry => entry.date === sprintDate.value) || null,
)
const sprintLocked = computed(() => currentSprintSummary.value?.state === 'closed')

async function refreshTree() {
  tree.value = await api.tree(sprintDate.value)
}

async function refreshSprintLifecycle() {
  const [history, review] = await Promise.all([
    api.sprintHistory(),
    api.sprintReview(sprintDate.value),
  ])
  sprintHistory.value = history
  sprintReview.value = review
}

async function refreshSavedViews() {
  savedViews.value = await api.savedViews()
}

function facetQueryParams(): Record<string, string | boolean> {
  const params: Record<string, string | boolean> = {}
  if (facetFilters.value.q) params.q = facetFilters.value.q
  if (facetFilters.value.context_ids.length) {
    params.context_ids = facetFilters.value.context_ids.join(',')
  }
  if (facetFilters.value.principal_ids.length) {
    params.principal_ids = facetFilters.value.principal_ids.join(',')
  }
  if (facetFilters.value.tag_ids.length) {
    params.tag_ids = facetFilters.value.tag_ids.join(',')
  }
  if (facetFilters.value.states.length) {
    params.states = facetFilters.value.states.join(',')
  }
  if (facetFilters.value.types.length) {
    params.types = facetFilters.value.types.join(',')
  }
  return params
}

function currentSavedViewDefinition(): SavedViewDefinition {
  const active = activeSavedViewId.value
    ? savedViews.value.find(view => view.id === activeSavedViewId.value)
    : null
  return {
    base_filters: { ...(selectedNode.value?.filters || {}) },
    base_label: active?.filters.base_label || selectedNode.value?.text || 'Alle',
    facets: {
      q: facetFilters.value.q,
      context_ids: [...facetFilters.value.context_ids],
      principal_ids: [...facetFilters.value.principal_ids],
      tag_ids: [...facetFilters.value.tag_ids],
      states: [...facetFilters.value.states],
      types: [...facetFilters.value.types],
    },
  }
}

async function refreshReferenceData() {
  const [contextData, tagData, principalData] = await Promise.all([
    api.contexts(),
    api.tags(),
    api.principals(),
  ])
  contexts.value = contextData
  tags.value = tagData
  principals.value = principalData
}

async function refreshSettingsData() {
  const [contextData, principalData, contextEdgeData, principalEdgeData] =
    await Promise.all([
      api.contexts(undefined, true),
      api.principals(undefined, true),
      api.contextRelations(),
      api.principalRelations(),
    ])
  settingsContexts.value = contextData
  settingsPrincipals.value = principalData
  contextRelations.value = contextEdgeData
  principalRelations.value = principalEdgeData

  if (
    selectedSettingsContextId.value &&
    contextData.some(entry => entry.id === selectedSettingsContextId.value)
  ) {
    await loadContextPrincipals(selectedSettingsContextId.value)
  } else {
    selectedSettingsContextId.value = null
    contextPrincipalRelations.value = []
  }

  if (
    selectedSettingsPrincipalId.value &&
    principalData.some(entry => entry.id === selectedSettingsPrincipalId.value)
  ) {
    selectedEffectivePrincipal.value = await api.effectivePrincipal(
      selectedSettingsPrincipalId.value,
    )
  } else {
    selectedSettingsPrincipalId.value = null
    selectedEffectivePrincipal.value = null
  }
}

function settingsErrorText(value: unknown) {
  const raw = value instanceof Error ? value.message : String(value)
  try {
    const parsed = JSON.parse(raw)
    return parsed.detail || raw
  } catch {
    return raw
  }
}

async function settingsAction<T>(action: () => Promise<T>): Promise<T | undefined> {
  settingsError.value = ''
  try {
    return await action()
  } catch (value) {
    settingsError.value = settingsErrorText(value)
    return undefined
  }
}

async function loadContextPrincipals(contextId: string | null) {
  selectedSettingsContextId.value = contextId
  contextPrincipalRelations.value = contextId
    ? await api.contextPrincipals(contextId)
    : []
}

async function loadRelations(itemId: string) {
  selectedRelations.value = await api.itemRelations(itemId)
}

async function loadHistory(itemId: string) {
  selectedHistory.value = await api.itemHistory(itemId)
}

async function loadRelationCandidates(itemId: string) {
  const candidates = await api.items({ sprint_date: sprintDate.value })
  relationCandidates.value = candidates.filter(
    entry => entry.id !== itemId && entry.state !== 'archived',
  )
}

async function selectItem(item: Item) {
  selectedItem.value = item
  await Promise.all([
    loadRelations(item.id),
    loadHistory(item.id),
    loadRelationCandidates(item.id),
  ])
}

async function refreshSelectedItem() {
  if (!selectedItem.value) return
  selectedItem.value = await api.item(selectedItem.value.id, sprintDate.value)
  await Promise.all([
    loadRelations(selectedItem.value.id),
    loadHistory(selectedItem.value.id),
  ])
}

async function openRelated(itemId: string) {
  const item = await api.item(itemId, sprintDate.value)
  await selectItem(item)
}

async function loadItems(
  filters: Record<string, string | boolean> = selectedNode.value?.filters || {},
) {
  loading.value = true
  try {
    const params = {
      ...filters,
      ...facetQueryParams(),
      sprint_date: sprintDate.value,
    }
    const [itemData, facets] = await Promise.all([
      api.items(params),
      api.facets(params),
    ])
    items.value = itemData
    facetData.value = facets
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
    const [, , , , info] = await Promise.all([
      refreshTree(),
      refreshReferenceData(),
      refreshSprintLifecycle(),
      refreshSavedViews(),
      api.buildInfo(),
    ])
    buildInfo.value = info
    const root = tree.value[0]
    const inbox = root?.children.find(node => node.id === 'view:inbox')
    selectedNode.value = inbox || root || null
    await loadItems()
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  }
}

async function openSettings() {
  mode.value = 'settings'
  assignMode.value = false
  settingsError.value = ''
  await Promise.all([refreshReferenceData(), refreshSettingsData()])
}

function openWork() {
  mode.value = 'work'
}

async function selectNode(node: TreeNode) {
  assignMode.value = false
  activeSavedViewId.value = null
  markedIds.value = []
  selectedNode.value = node
  selectedItem.value = null
  selectedHistory.value = []
  selectedRelations.value = { incoming: [], outgoing: [] }
  relationCandidates.value = []
  await loadItems(node.filters)
}

async function assignSelectedItemToNode(node: TreeNode) {
  if (!selectedItem.value) return
  const path = typeof node.filters.context_path === 'string'
    ? node.filters.context_path.split(',').filter(Boolean)
    : []
  if (!path.length) return

  const ids = new Set(selectedItem.value.contexts.map(entry => entry.id))
  path.forEach(id => ids.add(id))

  selectedItem.value = await api.updateItem(
    selectedItem.value.id,
    { context_ids: [...ids] },
    sprintDate.value,
  )

  assignMode.value = false
  selectedNode.value = node
  await Promise.all([
    refreshTree(),
    loadItems(node.filters),
    loadHistory(selectedItem.value.id),
  ])
}

async function handleTreeNode(node: TreeNode) {
  if (assignMode.value && selectedItem.value) {
    await assignSelectedItemToNode(node)
    return
  }
  await selectNode(node)
}

async function dropItemOnContext(node: TreeNode, itemId: string) {
  const path = typeof node.filters.context_path === 'string'
    ? node.filters.context_path.split(',').filter(Boolean)
    : []
  if (!path.length) return

  error.value = ''
  try {
    const source =
      items.value.find(item => item.id === itemId) ||
      await api.item(itemId, sprintDate.value)
    const contextIds = new Set(source.contexts.map(entry => entry.id))
    path.forEach(id => contextIds.add(id))

    const updated = await api.updateItem(
      itemId,
      { context_ids: [...contextIds] },
      sprintDate.value,
    )

    if (selectedItem.value?.id === itemId) {
      selectedItem.value = updated
      await loadHistory(itemId)
    }

    await Promise.all([
      refreshTree(),
      loadItems(),
    ])
  } catch (value) {
    error.value = value instanceof Error ? value.message : String(value)
  }
}

async function dropItemOnProcess(sourceId: string, processId: string) {
  if (sourceId === processId) return
  error.value = ''
  try {
    await api.createItemRelation(
      sourceId,
      processId,
      'part_of',
      'outgoing',
    )
    await Promise.all([
      refreshTree(),
      loadItems(),
    ])
    if (
      selectedItem.value &&
      [sourceId, processId].includes(selectedItem.value.id)
    ) {
      await refreshSelectedItem()
    }
  } catch (value) {
    error.value = value instanceof Error ? value.message : String(value)
  }
}

async function reorderSprintItems(sourceId: string, targetId: string) {
  if (!sprintMode.value || sprintLocked.value || sourceId === targetId) return

  const source = items.value.find(entry => entry.id === sourceId)
  const target = items.value.find(entry => entry.id === targetId)
  if (!source || !target || source.sprint_kind !== target.sprint_kind) return

  const sameKind = items.value.filter(
    entry => entry.sprint_kind === source.sprint_kind,
  )
  const sourceIndex = sameKind.findIndex(entry => entry.id === sourceId)
  const targetIndex = sameKind.findIndex(entry => entry.id === targetId)
  if (sourceIndex < 0 || targetIndex < 0) return

  const reorderedGroup = [...sameKind]
  const [moved] = reorderedGroup.splice(sourceIndex, 1)
  reorderedGroup.splice(targetIndex, 0, moved)

  const focus = source.sprint_kind === 'focus'
    ? reorderedGroup
    : items.value.filter(entry => entry.sprint_kind === 'focus')
  const optional = source.sprint_kind === 'optional'
    ? reorderedGroup
    : items.value.filter(entry => entry.sprint_kind === 'optional')

  await api.setSprintOrder(
    [...focus, ...optional].map(entry => entry.id),
    sprintDate.value,
  )
  await loadItems()
}

async function changeFacetFilters(next: FacetFilters) {
  facetFilters.value = next
  await loadItems()
}

async function applySavedView(viewId: string) {
  const view = savedViews.value.find(entry => entry.id === viewId)
  if (!view) return

  activeSavedViewId.value = view.id
  facetFilters.value = {
    q: view.filters.facets?.q || '',
    context_ids: [...(view.filters.facets?.context_ids || [])],
    principal_ids: [...(view.filters.facets?.principal_ids || [])],
    tag_ids: [...(view.filters.facets?.tag_ids || [])],
    states: [...(view.filters.facets?.states || [])],
    types: [...(view.filters.facets?.types || [])],
  }
  selectedNode.value = {
    id: `saved:${view.id}`,
    text: view.name,
    kind: 'saved_view',
    count: 0,
    filters: { ...(view.filters.base_filters || {}) },
    children: [],
  }
  selectedItem.value = null
  selectedRelations.value = { incoming: [], outgoing: [] }
  relationCandidates.value = []
  markedIds.value = []
  await loadItems(selectedNode.value.filters)
}

async function saveCurrentView() {
  const name = window.prompt('Name der gespeicherten View')?.trim()
  if (!name) return
  const created = await api.createSavedView(name, currentSavedViewDefinition())
  await refreshSavedViews()
  activeSavedViewId.value = created.id
}

async function updateSavedView(viewId: string) {
  await api.updateSavedView(viewId, {
    filters: currentSavedViewDefinition(),
  })
  await refreshSavedViews()
}

async function deleteSavedView(viewId: string) {
  const view = savedViews.value.find(entry => entry.id === viewId)
  if (!view) return
  if (!window.confirm(`Gespeicherte View „${view.name}“ löschen?`)) return
  await api.deleteSavedView(viewId)
  activeSavedViewId.value = null
  await refreshSavedViews()
}

async function createItem(title: string) {
  const item = await api.createItem(title)
  await Promise.all([refreshTree(), loadItems()])
  await selectItem(item)
}

async function saveItem(payload: Record<string, unknown>) {
  if (!selectedItem.value) return
  selectedItem.value = await api.updateItem(
    selectedItem.value.id,
    payload,
    sprintDate.value,
  )
  await Promise.all([
    refreshTree(),
    loadItems(),
    loadRelations(selectedItem.value.id),
    loadHistory(selectedItem.value.id),
  ])
}

async function setSprint(included: boolean, kind: string) {
  if (!selectedItem.value || sprintLocked.value) return
  selectedItem.value = await api.setSprint(
    selectedItem.value.id,
    included,
    kind,
    sprintDate.value,
  )
  await Promise.all([
    refreshTree(),
    loadItems(),
    refreshSprintLifecycle(),
    loadHistory(selectedItem.value.id),
  ])
}

async function createTag(name: string) {
  const value = name.trim()
  if (!value) return
  const tag = await api.createTag(value)
  tags.value = await api.tags()

  if (selectedItem.value) {
    const ids = new Set(selectedItem.value.tags.map(entry => entry.id))
    ids.add(tag.id)
    selectedItem.value = await api.updateItem(
      selectedItem.value.id,
      { tag_ids: [...ids] },
      sprintDate.value,
    )
    await loadHistory(selectedItem.value.id)
  }
  await loadItems()
}

async function renameTag(id: string, name: string) {
  await api.renameTag(id, name)
  tags.value = await api.tags()
  await Promise.all([refreshSelectedItem(), loadItems()])
}

async function addItemPrincipal(principalId: string, relationType: string) {
  if (!selectedItem.value) return
  await api.addItemPrincipal(selectedItem.value.id, principalId, relationType)
  await Promise.all([refreshSelectedItem(), refreshTree(), loadItems()])
}

async function removeItemPrincipal(relationId: string) {
  await api.deleteItemPrincipal(relationId)
  await Promise.all([refreshSelectedItem(), refreshTree(), loadItems()])
}

async function addItemRelation(
  targetItemId: string,
  relationType: string,
  direction: 'incoming' | 'outgoing',
) {
  if (!selectedItem.value) return
  await api.createItemRelation(
    selectedItem.value.id,
    targetItemId,
    relationType,
    direction,
  )
  await Promise.all([
    loadRelations(selectedItem.value.id),
    loadHistory(selectedItem.value.id),
  ])
}

async function removeItemRelation(relationId: string) {
  if (!selectedItem.value) return
  await api.deleteItemRelation(relationId)
  await Promise.all([
    loadRelations(selectedItem.value.id),
    loadHistory(selectedItem.value.id),
  ])
}

function markItem(id: string, checked: boolean) {
  const ids = new Set(markedIds.value)
  if (checked) ids.add(id)
  else ids.delete(id)
  markedIds.value = [...ids]
}

function selectAllVisible() {
  markedIds.value = items.value.map(item => item.id)
}

async function applyBulkAction(
  action: Partial<Omit<BulkItemAction, 'item_ids'>>,
) {
  if (!markedIds.value.length) return
  const affected = new Set(markedIds.value)
  const updated = await api.bulkUpdateItems(
    {
      item_ids: markedIds.value,
      ...action,
    },
    sprintDate.value,
  )

  await Promise.all([
    refreshTree(),
    loadItems(),
    refreshSprintLifecycle(),
  ])

  markedIds.value = markedIds.value.filter(
    id => items.value.some(item => item.id === id),
  )

  if (selectedItem.value && affected.has(selectedItem.value.id)) {
    const refreshed =
      updated.find(item => item.id === selectedItem.value?.id) ||
      items.value.find(item => item.id === selectedItem.value?.id)
    if (refreshed) await selectItem(refreshed)
    else {
      selectedItem.value = null
      selectedHistory.value = []
    }
  }
}

function reviewKeyHandler(event: KeyboardEvent) {
  if (mode.value !== 'work' || event.metaKey || event.ctrlKey || event.altKey) return

  const target = event.target as HTMLElement | null
  const tagName = target?.tagName?.toLowerCase()
  if (
    tagName === 'input' ||
    tagName === 'textarea' ||
    tagName === 'select' ||
    target?.isContentEditable
  ) {
    return
  }

  const key = event.key.toLowerCase()

  if (key === 'c' || key === 'n') {
    event.preventDefault()
    captureForm.value?.focus()
    return
  }

  if (key === 'i') {
    const inbox = tree.value[0]?.children.find(node => node.id === 'view:inbox')
    if (inbox) {
      event.preventDefault()
      void selectNode(inbox)
    }
    return
  }

  if (key === 'r') {
    const sprint = tree.value[0]?.children.find(node => node.id === 'view:sprint')
    if (sprint) {
      event.preventDefault()
      void selectNode(sprint)
    }
    return
  }

  if (key === 'escape') {
    markedIds.value = []
    return
  }

  if (key === 'a') {
    event.preventDefault()
    selectAllVisible()
    return
  }

  if (key === 'x' && selectedItem.value) {
    event.preventDefault()
    markItem(
      selectedItem.value.id,
      !markedIds.value.includes(selectedItem.value.id),
    )
    return
  }

  if ((key === 'j' || key === 'k') && items.value.length) {
    event.preventDefault()
    const currentIndex = selectedItem.value
      ? items.value.findIndex(item => item.id === selectedItem.value?.id)
      : -1
    let nextIndex = 0
    if (key === 'j') {
      nextIndex = currentIndex < 0
        ? 0
        : Math.min(items.value.length - 1, currentIndex + 1)
    } else {
      nextIndex = currentIndex < 0
        ? items.value.length - 1
        : Math.max(0, currentIndex - 1)
    }
    void selectItem(items.value[nextIndex])
  }
}

onMounted(() => window.addEventListener('keydown', reviewKeyHandler))
onBeforeUnmount(() => window.removeEventListener('keydown', reviewKeyHandler))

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
  await Promise.all([
    refreshTree(),
    loadItems(),
    loadRelations(parentId),
    loadHistory(parentId),
  ])
}

async function carryOverSprint(itemIds: string[]) {
  if (sprintLocked.value || !itemIds.length) return
  await api.carryOverSprint(sprintDate.value, itemIds)
  await Promise.all([
    refreshTree(),
    loadItems(),
    refreshSprintLifecycle(),
    selectedItem.value ? loadHistory(selectedItem.value.id) : Promise.resolve(),
  ])
}

async function closeSprint() {
  await api.closeSprint(sprintDate.value)
  await Promise.all([
    refreshTree(),
    loadItems(),
    refreshSprintLifecycle(),
    refreshSelectedItem(),
  ])
}

async function reopenSprint() {
  await api.reopenSprint(sprintDate.value)
  await Promise.all([
    refreshTree(),
    loadItems(),
    refreshSprintLifecycle(),
    refreshSelectedItem(),
  ])
}

async function setPlanningDate(value: string) {
  if (!value) return
  sprintDate.value = value
  await Promise.all([refreshTree(), refreshSprintLifecycle()])

  if (sprintMode.value) {
    const sprintNode = tree.value[0]?.children.find(node => node.id === 'view:sprint')
    if (sprintNode) selectedNode.value = sprintNode
    await loadItems(sprintNode?.filters || { sprint: true })
  } else {
    await loadItems()
  }

  await refreshSelectedItem()
}

async function moveSprintItem(itemId: string, direction: -1 | 1) {
  if (sprintLocked.value) return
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

  await api.setSprintOrder(
    [...focus, ...optional].map(entry => entry.id),
    sprintDate.value,
  )
  await loadItems()
}

async function createSettingsContext(kind: Context['kind'], name: string) {
  const created = await settingsAction(() => api.createContext(kind, name))
  if (!created) return
  selectedSettingsContextId.value = created.id
  await Promise.all([
    refreshReferenceData(),
    refreshSettingsData(),
    refreshTree(),
    loadItems(),
  ])
}

async function updateSettingsContext(
  contextId: string,
  payload: Record<string, unknown>,
) {
  const updated = await settingsAction(() => api.updateContext(contextId, payload))
  if (!updated) return
  await Promise.all([
    refreshReferenceData(),
    refreshSettingsData(),
    refreshTree(),
    loadItems(),
  ])
}

async function moveSettingsContext(contextId: string, direction: -1 | 1) {
  const current = settingsContexts.value.find(entry => entry.id === contextId)
  if (!current || current.archived || current.is_fallback) return

  const movable = settingsContexts.value
    .filter(
      entry =>
        entry.kind === current.kind &&
        !entry.archived &&
        !entry.is_fallback,
    )
    .sort((a, b) => a.position - b.position || a.name.localeCompare(b.name))

  const index = movable.findIndex(entry => entry.id === contextId)
  const target = index + direction
  if (index < 0 || target < 0 || target >= movable.length) return

  const reordered = [...movable]
  const [moved] = reordered.splice(index, 1)
  reordered.splice(target, 0, moved)

  const fallbackIds = settingsContexts.value
    .filter(
      entry =>
        entry.kind === current.kind &&
        !entry.archived &&
        entry.is_fallback,
    )
    .map(entry => entry.id)

  const result = await settingsAction(() =>
    api.setContextOrder([
      ...reordered.map(entry => entry.id),
      ...fallbackIds,
    ]),
  )
  if (!result) return
  await Promise.all([refreshSettingsData(), refreshTree()])
}

async function linkSettingsContext(parentId: string, childId: string) {
  const relation = await settingsAction(() =>
    api.createContextRelation(parentId, childId),
  )
  if (!relation) return
  await Promise.all([refreshSettingsData(), refreshTree()])
}

async function unlinkSettingsContext(relationId: string) {
  const result = await settingsAction(() => api.deleteContextRelation(relationId))
  if (result === undefined && settingsError.value) return
  await Promise.all([refreshSettingsData(), refreshTree()])
}

async function createSettingsPrincipal(kind: Principal['kind'], name: string) {
  const created = await settingsAction(() => api.createPrincipal(kind, name))
  if (!created) return
  selectedSettingsPrincipalId.value = created.id
  await Promise.all([refreshReferenceData(), refreshSettingsData()])
}

async function updateSettingsPrincipal(
  principalId: string,
  payload: Record<string, unknown>,
) {
  const updated = await settingsAction(() =>
    api.updatePrincipal(principalId, payload),
  )
  if (!updated) return
  await Promise.all([refreshReferenceData(), refreshSettingsData(), loadItems()])
}

async function bindSettingsExternalIdentity(
  principalId: string,
  payload: {
    provider: string
    external_id: string
    username?: string
    display_name?: string
  },
) {
  const principal = settingsPrincipals.value.find(entry => entry.id === principalId)
  if (!principal) return
  const binding = await settingsAction(() =>
    api.bindExternalIdentity(principalId, {
      provider: payload.provider,
      external_kind: principal.kind === 'person' ? 'user' : 'group',
      external_id: payload.external_id,
      username: payload.username,
      display_name: payload.display_name,
    }),
  )
  if (!binding) return
  await refreshSettingsData()
}

async function unbindSettingsExternalIdentity(bindingId: string) {
  const result = await settingsAction(() =>
    api.deleteExternalIdentityBinding(bindingId),
  )
  if (result === undefined && settingsError.value) return
  await refreshSettingsData()
}

async function linkSettingsPrincipal(
  fromId: string,
  toId: string,
  relationType: string,
) {
  const relation = await settingsAction(() =>
    api.createPrincipalRelation(fromId, toId, relationType),
  )
  if (!relation) return
  await refreshSettingsData()
}

async function unlinkSettingsPrincipal(relationId: string) {
  const result = await settingsAction(() => api.deletePrincipalRelation(relationId))
  if (result === undefined && settingsError.value) return
  await refreshSettingsData()
}

async function linkContextPrincipal(
  contextId: string,
  principalId: string,
  relationType: string,
) {
  const relation = await settingsAction(() =>
    api.addContextPrincipal(contextId, principalId, relationType),
  )
  if (!relation) return
  await loadContextPrincipals(contextId)
}

async function unlinkContextPrincipal(relationId: string) {
  const result = await settingsAction(() => api.deleteContextPrincipal(relationId))
  if (result === undefined && settingsError.value) return
  await loadContextPrincipals(selectedSettingsContextId.value)
}

async function selectSettingsPrincipal(principalId: string) {
  selectedSettingsPrincipalId.value = principalId
  settingsError.value = ''
  selectedEffectivePrincipal.value = await settingsAction(() =>
    api.effectivePrincipal(principalId),
  ) || null
}

init()
</script>

<template>
  <div class="app-shell" :class="{ 'settings-mode': mode === 'settings' }">
    <header class="topbar border-bottom">
      <div>
        <span class="brand">IMP</span>
        <span class="text-secondary ms-2">Integrated Management Plane</span>
      </div>
      <div class="d-flex align-items-center gap-2">
        <div class="btn-group btn-group-sm">
          <button
            class="btn"
            :class="mode === 'work' ? 'btn-primary' : 'btn-outline-secondary'"
            type="button"
            @click="openWork"
          >
            Arbeit
          </button>
          <button
            class="btn"
            :class="mode === 'settings' ? 'btn-primary' : 'btn-outline-secondary'"
            type="button"
            @click="openSettings"
          >
            <i class="bi bi-gear me-1" />
            Einstellungen
          </button>
        </div>
        <div class="build-identity text-end" data-testid="build-info">
          <span class="badge text-bg-light border">PoC</span>
          <div class="build-identity-line">
            {{ buildInfo.commit.slice(0, 7) }} · {{ buildInfo.built_at }}
          </div>
        </div>
      </div>
    </header>

    <template v-if="mode === 'work'">
      <div class="capture-row border-bottom">
        <NewItemForm ref="captureForm" @create="createItem" />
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

          <div v-if="assignMode && selectedItem" class="assign-hint">
            <strong>{{ selectedItem.title }}</strong>
            <div>Context-Knoten im Baum anklicken.</div>
          </div>

          <ImpTreeNode
            v-for="node in tree"
            :key="node.id"
            :node="node"
            :selected-id="selectedNode?.id"
            :level="0"
            @select="handleTreeNode"
            @drop-item="dropItemOnContext"
          />
          <div class="work-keyboard-hint">
            <kbd>C</kbd>/<kbd>N</kbd> Erfassen · <kbd>I</kbd> Inbox ·
            <kbd>R</kbd> Review · <kbd>J</kbd>/<kbd>K</kbd> Navigieren
          </div>
        </aside>

        <section class="list-pane border-end">
          <div class="pane-heading d-flex justify-content-between">
            <span>{{ selectedNode?.text || 'Alle' }}</span>
            <span class="text-secondary">{{ items.length }}</span>
          </div>

          <SearchFilterPanel
            :facets="facetData"
            :filters="facetFilters"
            :saved-views="savedViews"
            :active-saved-view-id="activeSavedViewId"
            @change="changeFacetFilters"
            @apply-saved="applySavedView"
            @save-current="saveCurrentView"
            @update-saved="updateSavedView"
            @delete-saved="deleteSavedView"
          />

          <SprintReviewPanel
            v-if="sprintMode"
            :sprint-date="sprintDate"
            :summary="currentSprintSummary"
            :review="sprintReview"
            :history="sprintHistory"
            @date-change="setPlanningDate"
            @close="closeSprint"
            @reopen="reopenSprint"
            @carry="carryOverSprint"
          />

          <BulkActionPanel
            v-if="markedIds.length"
            :count="markedIds.length"
            :contexts="contexts"
            :tags="tags"
            :principals="principals"
            :sprint-locked="sprintLocked"
            @apply="applyBulkAction"
            @bundle="createBundle"
            @select-all="selectAllVisible"
            @clear="markedIds = []"
          />

          <div v-if="loading" class="p-3 text-secondary">Lade …</div>
          <ItemList
            v-else
            :items="items"
            :selected-id="selectedItem?.id"
            :marked-ids="markedIds"
            :sprint-mode="sprintMode"
            :sprint-locked="sprintLocked"
            @select="selectItem"
            @mark="markItem"
            @move="moveSprintItem"
            @reorder="reorderSprintItems"
            @drop-on-process="dropItemOnProcess"
          />
        </section>

        <section class="detail-pane">
          <ItemDetail
            v-if="selectedItem"
            :item="selectedItem"
            :contexts="contexts"
            :tags="tags"
            :principals="principals"
            :relations="selectedRelations"
            :history="selectedHistory"
            :relation-candidates="relationCandidates"
            :sprint-locked="sprintLocked"
            @save="saveItem"
            @sprint="setSprint"
            @create-tag="createTag"
            @rename-tag="renameTag"
            @create-child="createChild"
            @open-related="openRelated"
            @add-principal="addItemPrincipal"
            @remove-principal="removeItemPrincipal"
            @add-relation="addItemRelation"
            @remove-relation="removeItemRelation"
          />
          <div v-else class="empty-detail">
            <i class="bi bi-card-text fs-1 text-secondary" />
            <div>Item auswählen, um Details zu bearbeiten.</div>
          </div>
        </section>
      </main>
    </template>

    <main v-else class="settings-main">
      <div v-if="error" class="alert alert-danger m-3">{{ error }}</div>
      <SettingsPanel
        :contexts="settingsContexts"
        :context-relations="contextRelations"
        :principals="settingsPrincipals"
        :principal-relations="principalRelations"
        :context-principal-relations="contextPrincipalRelations"
        :selected-context-id="selectedSettingsContextId"
        :selected-principal-id="selectedSettingsPrincipalId"
        :effective-principal="selectedEffectivePrincipal"
        :error="settingsError"
        @create-context="createSettingsContext"
        @update-context="updateSettingsContext"
        @move-context="moveSettingsContext"
        @link-context="linkSettingsContext"
        @unlink-context="unlinkSettingsContext"
        @select-context="loadContextPrincipals"
        @create-principal="createSettingsPrincipal"
        @update-principal="updateSettingsPrincipal"
        @select-principal="selectSettingsPrincipal"
        @bind-external="bindSettingsExternalIdentity"
        @unbind-external="unbindSettingsExternalIdentity"
        @link-principal="linkSettingsPrincipal"
        @unlink-principal="unlinkSettingsPrincipal"
        @link-context-principal="linkContextPrincipal"
        @unlink-context-principal="unlinkContextPrincipal"
        @clear-error="settingsError = ''"
      />
    </main>
  </div>
</template>
