import type { Item, ItemRelations, Lookup, Lookups, TreeNode } from './types'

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
  return response.json()
}

export const api = {
  tree: (sprintDate?: string) => request<TreeNode[]>(withSprintDate('/api/tree', sprintDate)),
  lookups: () => request<Lookups>('/api/lookups'),
  items: (filters: Record<string, string | boolean> = {}) => {
    const params = new URLSearchParams()
    Object.entries(filters).forEach(([key, value]) => params.set(key, String(value)))
    const suffix = params.size ? `?${params.toString()}` : ''
    return request<Item[]>(`/api/items${suffix}`)
  },
  createItem: (title: string) =>
    request<Item>('/api/items', {
      method: 'POST',
      body: JSON.stringify({ title, description: '', type: 'idea', state: 'open' }),
    }),
  updateItem: (id: string, payload: Record<string, unknown>, sprintDate?: string) =>
    request<Item>(withSprintDate(`/api/items/${id}`, sprintDate), {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  createLookup: (kind: keyof Lookups, name: string) =>
    request<Lookup>(`/api/lookups/${kind}`, {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),
  renameLookup: (kind: keyof Lookups, id: string, name: string) =>
    request(`/api/lookups/${kind}/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ name }),
    }),
  linkOrganisationFunction: (organisationId: string, functionId: string) =>
    request<{ ok: boolean }>(`/api/context/organisations/${organisationId}/functions/${functionId}`, {
      method: 'PUT',
    }),
  linkFunctionTopic: (functionId: string, topicId: string) =>
    request<{ ok: boolean }>(`/api/context/functions/${functionId}/topics/${topicId}`, {
      method: 'PUT',
    }),
  item: (id: string, sprintDate?: string) =>
    request<Item>(withSprintDate(`/api/items/${id}`, sprintDate)),
  itemRelations: (id: string) => request<ItemRelations>(`/api/items/${id}/relations`),
  createChild: (parentId: string, title: string, type: 'action' | 'process') =>
    request<Item>(`/api/items/${parentId}/children`, {
      method: 'POST',
      body: JSON.stringify({ title, type }),
    }),
  createBundle: (title: string, itemIds: string[]) =>
    request<Item>('/api/items/bundle', {
      method: 'POST',
      body: JSON.stringify({ title, item_ids: itemIds }),
    }),
  setSprintOrder: (itemIds: string[], sprintDate?: string) =>
    request<{ ok: boolean }>(withSprintDate('/api/sprint/order', sprintDate), {
      method: 'PUT',
      body: JSON.stringify({ item_ids: itemIds }),
    }),
  carryOverSprint: (sprintDate?: string) =>
    request<{ copied: number }>(withSprintDate('/api/sprint/carry-over', sprintDate), {
      method: 'POST',
    }),
  setSprint: (id: string, included: boolean, kind = 'focus', sprintDate?: string) =>
    request<Item>(withSprintDate(`/api/items/${id}/sprint`, sprintDate), {
      method: 'PUT',
      body: JSON.stringify({ included, kind }),
    }),
}
