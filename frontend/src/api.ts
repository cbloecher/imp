import type {
  BuildInfo,
  Context,
  ContextPrincipalRelation,
  BulkItemAction,
  ContextRelation,
  EffectivePrincipal,
  Facets,
  Item,
  ItemEvent,
  ItemRelations,
  Principal,
  PrincipalExternalBinding,
  PrincipalRelation,
  SprintReview,
  SavedView,
  SavedViewDefinition,
  SprintSummary,
  Tag,
  TreeNode,
} from './types'

const API_BASE = import.meta.env.VITE_API_BASE || ''

function withSprintDate(path: string, sprintDate?: string) {
  if (!sprintDate) return path
  const separator = path.includes('?') ? '&' : '?'
  return `${path}${separator}sprint_date=${encodeURIComponent(sprintDate)}`
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `HTTP ${response.status}`)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export const api = {
  buildInfo: () => request<BuildInfo>('/build-info'),

  tree: (sprintDate?: string) =>
    request<TreeNode[]>(withSprintDate('/api/tree', sprintDate)),

  contexts: (kind?: string, includeArchived = false) => {
    const params = new URLSearchParams()
    if (kind) params.set('kind', kind)
    if (includeArchived) params.set('include_archived', 'true')
    const suffix = params.size ? `?${params.toString()}` : ''
    return request<Context[]>(`/api/contexts${suffix}`)
  },
  createContext: (
    kind: Context['kind'],
    name: string,
    description = '',
    isFallback = false,
  ) =>
    request<Context>('/api/contexts', {
      method: 'POST',
      body: JSON.stringify({
        kind,
        name,
        description,
        is_fallback: isFallback,
      }),
    }),
  setContextOrder: (contextIds: string[]) =>
    request<{ ok: boolean }>('/api/contexts/order', {
      method: 'PUT',
      body: JSON.stringify({ context_ids: contextIds }),
    }),
  updateContext: (id: string, payload: Record<string, unknown>) =>
    request<Context>(`/api/contexts/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  contextRelations: () => request<ContextRelation[]>('/api/context-relations'),
  createContextRelation: (
    parentId: string,
    childId: string,
    relationType = 'contains',
  ) =>
    request<ContextRelation>('/api/context-relations', {
      method: 'POST',
      body: JSON.stringify({
        parent_id: parentId,
        child_id: childId,
        relation_type: relationType,
      }),
    }),
  updateContextRelation: (id: string, position: number) =>
    request<ContextRelation>(`/api/context-relations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ position }),
    }),
  deleteContextRelation: (id: string) =>
    request<void>(`/api/context-relations/${id}`, { method: 'DELETE' }),

  tags: () => request<Tag[]>('/api/tags'),
  createTag: (name: string) =>
    request<Tag>('/api/tags', {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),
  renameTag: (id: string, name: string) =>
    request<Tag>(`/api/tags/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ name }),
    }),

  principals: (kind?: string, includeArchived = false) => {
    const params = new URLSearchParams()
    if (kind) params.set('kind', kind)
    if (includeArchived) params.set('include_archived', 'true')
    const suffix = params.size ? `?${params.toString()}` : ''
    return request<Principal[]>(`/api/principals${suffix}`)
  },
  createPrincipal: (kind: Principal['kind'], name: string, description = '') =>
    request<Principal>('/api/principals', {
      method: 'POST',
      body: JSON.stringify({ kind, name, description }),
    }),
  updatePrincipal: (id: string, payload: Record<string, unknown>) =>
    request<Principal>(`/api/principals/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  bindExternalIdentity: (
    principalId: string,
    payload: {
      provider: string
      external_kind: 'user' | 'group'
      external_id: string
      username?: string
      display_name?: string
    },
  ) =>
    request<PrincipalExternalBinding>(`/api/principals/${principalId}/external-bindings`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteExternalIdentityBinding: (bindingId: string) =>
    request<void>(`/api/principal-external-bindings/${bindingId}`, {
      method: 'DELETE',
    }),
  effectivePrincipal: (principalId: string) =>
    request<EffectivePrincipal>(`/api/principals/${principalId}/effective`),
  principalRelations: () =>
    request<PrincipalRelation[]>('/api/principal-relations'),
  createPrincipalRelation: (
    fromPrincipalId: string,
    toPrincipalId: string,
    relationType: string,
    properties: Record<string, unknown> = {},
  ) =>
    request<PrincipalRelation>(`/api/principals/${fromPrincipalId}/relations`, {
      method: 'POST',
      body: JSON.stringify({
        to_principal_id: toPrincipalId,
        relation_type: relationType,
        properties,
      }),
    }),
  deletePrincipalRelation: (id: string) =>
    request<void>(`/api/principal-relations/${id}`, { method: 'DELETE' }),

  contextPrincipals: (contextId: string) =>
    request<ContextPrincipalRelation[]>(`/api/contexts/${contextId}/principals`),
  addContextPrincipal: (
    contextId: string,
    principalId: string,
    relationType: string,
    properties: Record<string, unknown> = {},
  ) =>
    request<ContextPrincipalRelation>(`/api/contexts/${contextId}/principals`, {
      method: 'POST',
      body: JSON.stringify({
        principal_id: principalId,
        relation_type: relationType,
        properties,
      }),
    }),
  deleteContextPrincipal: (id: string) =>
    request<void>(`/api/context-principal-relations/${id}`, { method: 'DELETE' }),

  facets: (filters: Record<string, string | boolean> = {}) => {
    const params = new URLSearchParams()
    Object.entries(filters).forEach(([key, value]) => params.set(key, String(value)))
    const suffix = params.size ? `?${params.toString()}` : ''
    return request<Facets>(`/api/facets${suffix}`)
  },
  savedViews: () => request<SavedView[]>('/api/saved-views'),
  createSavedView: (name: string, filters: SavedViewDefinition) =>
    request<SavedView>('/api/saved-views', {
      method: 'POST',
      body: JSON.stringify({ name, filters }),
    }),
  updateSavedView: (
    id: string,
    payload: { name?: string; filters?: SavedViewDefinition },
  ) =>
    request<SavedView>(`/api/saved-views/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSavedView: (id: string) =>
    request<void>(`/api/saved-views/${id}`, { method: 'DELETE' }),

  items: (filters: Record<string, string | boolean> = {}) => {
    const params = new URLSearchParams()
    Object.entries(filters).forEach(([key, value]) => params.set(key, String(value)))
    const suffix = params.size ? `?${params.toString()}` : ''
    return request<Item[]>(`/api/items${suffix}`)
  },
  createItem: (title: string) =>
    request<Item>('/api/items', {
      method: 'POST',
      body: JSON.stringify({
        title,
        description: '',
        type: 'idea',
        state: 'open',
      }),
    }),
  updateItem: (
    id: string,
    payload: Record<string, unknown>,
    sprintDate?: string,
  ) =>
    request<Item>(withSprintDate(`/api/items/${id}`, sprintDate), {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  item: (id: string, sprintDate?: string) =>
    request<Item>(withSprintDate(`/api/items/${id}`, sprintDate)),
  itemHistory: (id: string, limit = 100) =>
    request<ItemEvent[]>(`/api/items/${id}/history?limit=${limit}`),
  addItemPrincipal: (
    itemId: string,
    principalId: string,
    relationType: string,
    properties: Record<string, unknown> = {},
  ) =>
    request(`/api/items/${itemId}/principals`, {
      method: 'POST',
      body: JSON.stringify({
        principal_id: principalId,
        relation_type: relationType,
        properties,
      }),
    }),
  deleteItemPrincipal: (relationId: string) =>
    request<void>(`/api/item-principal-relations/${relationId}`, {
      method: 'DELETE',
    }),

  itemRelations: (id: string) =>
    request<ItemRelations>(`/api/items/${id}/relations`),
  createItemRelation: (
    itemId: string,
    targetItemId: string,
    relationType: string,
    direction: 'incoming' | 'outgoing' = 'outgoing',
  ) =>
    request(`/api/items/${itemId}/relations`, {
      method: 'POST',
      body: JSON.stringify({
        target_item_id: targetItemId,
        relation_type: relationType,
        direction,
      }),
    }),
  deleteItemRelation: (relationId: string) =>
    request<void>(`/api/item-relations/${relationId}`, {
      method: 'DELETE',
    }),
  createChild: (
    parentId: string,
    title: string,
    type: 'action' | 'process',
  ) =>
    request<Item>(`/api/items/${parentId}/children`, {
      method: 'POST',
      body: JSON.stringify({ title, type }),
    }),
  bulkUpdateItems: (
    payload: BulkItemAction,
    sprintDate?: string,
  ) =>
    request<Item[]>(withSprintDate('/api/items/bulk', sprintDate), {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  createBundle: (title: string, itemIds: string[]) =>
    request<Item>('/api/items/bundle', {
      method: 'POST',
      body: JSON.stringify({ title, item_ids: itemIds }),
    }),

  sprintHistory: (limit = 30) =>
    request<SprintSummary[]>(`/api/sprints?limit=${limit}`),
  sprintReview: (sprintDate?: string) =>
    request<SprintReview>(withSprintDate('/api/sprint/review', sprintDate)),
  closeSprint: (sprintDate?: string) =>
    request<SprintSummary>(withSprintDate('/api/sprint/close', sprintDate), {
      method: 'POST',
    }),
  reopenSprint: (sprintDate?: string) =>
    request<SprintSummary>(withSprintDate('/api/sprint/reopen', sprintDate), {
      method: 'POST',
    }),

  setSprintOrder: (itemIds: string[], sprintDate?: string) =>
    request<{ ok: boolean }>(withSprintDate('/api/sprint/order', sprintDate), {
      method: 'PUT',
      body: JSON.stringify({ item_ids: itemIds }),
    }),
  carryOverSprint: (sprintDate?: string, itemIds?: string[]) =>
    request<{ copied: number }>(
      withSprintDate('/api/sprint/carry-over', sprintDate),
      {
        method: 'POST',
        body: JSON.stringify({ item_ids: itemIds ?? null }),
      },
    ),
  setSprint: (
    id: string,
    included: boolean,
    kind = 'focus',
    sprintDate?: string,
  ) =>
    request<Item>(withSprintDate(`/api/items/${id}/sprint`, sprintDate), {
      method: 'PUT',
      body: JSON.stringify({ included, kind }),
    }),
}
