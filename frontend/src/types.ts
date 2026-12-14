export type ContextKind = 'organisation' | 'function' | 'topic'
export type PrincipalKind = 'person' | 'group'

export interface Context {
  id: string
  kind: ContextKind
  slug: string
  name: string
  description: string
  position: number
  is_fallback: boolean
  archived: boolean
}

export interface ContextRelation {
  id: string
  parent_id: string
  child_id: string
  relation_type: string
  position: number
}

export interface Tag {
  id: string
  slug: string
  name: string
}

export interface PrincipalExternalBinding {
  id: string
  provider: string
  external_kind: 'user' | 'group'
  external_id: string
  username?: string | null
  display_name?: string | null
}

export interface Principal {
  id: string
  kind: PrincipalKind
  slug: string
  name: string
  description: string
  archived: boolean
  external_bindings: PrincipalExternalBinding[]
}

export interface PrincipalRelation {
  id: string
  from_principal_id: string
  to_principal_id: string
  relation_type: string
  properties: Record<string, unknown>
}

export interface ContextPrincipalRelation {
  id: string
  context_id: string
  principal_id: string
  relation_type: string
  properties: Record<string, unknown>
  principal: Principal
}

export interface ItemPrincipalRelation {
  id: string
  relation_type: string
  properties: Record<string, unknown>
  principal: Principal
}

export interface SourceInfo {
  source_type: string
  source_name: string
  external_id: string
  external_url?: string | null
  source_state: string
}

export interface Item {
  id: string
  title: string
  description: string
  type: 'idea' | 'action' | 'commitment' | 'process' | 'waiting' | 'reference'
  state: 'open' | 'active' | 'done' | 'cancelled' | 'archived'
  due_at?: string | null
  review_after?: string | null
  contexts: Context[]
  tags: Tag[]
  principal_relations: ItemPrincipalRelation[]
  source?: SourceInfo | null
  in_current_sprint: boolean
  sprint_kind?: string | null
  created_at: string
  updated_at: string
}

export interface TreeNode {
  id: string
  text: string
  kind: string
  count: number
  filters: Record<string, string | boolean>
  children: TreeNode[]
}

export type ItemRelationType =
  | 'part_of'
  | 'depends_on'
  | 'blocks'
  | 'related'
  | 'follows'
  | 'derived_from'

export interface RelationItem {
  relation_id: string
  relation_type: ItemRelationType
  direction: 'incoming' | 'outgoing'
  item_id: string
  title: string
  type: string
  state: string
}

export interface ItemRelations {
  incoming: RelationItem[]
  outgoing: RelationItem[]
}


export interface SprintSummary {
  id: string
  date: string
  state: 'open' | 'closed'
  closed_at?: string | null
  total_items: number
  focus_items: number
  optional_items: number
  done_items: number
  open_items: number
  carried_items: number
  pool_items: number
}

export interface SprintReviewCandidate {
  item_id: string
  title: string
  type: string
  state: string
  kind: string
  position: number
  source_sprint_date: string
}

export interface SprintReview {
  previous_date?: string | null
  previous_state?: string | null
  candidates: SprintReviewCandidate[]
}


export interface FacetOption {
  key: string
  label: string
  count: number
  kind?: string | null
}

export interface Facets {
  total: number
  contexts: FacetOption[]
  principals: FacetOption[]
  tags: FacetOption[]
  states: FacetOption[]
  types: FacetOption[]
}

export interface FacetFilters {
  q: string
  context_ids: string[]
  principal_ids: string[]
  tag_ids: string[]
  states: string[]
  types: string[]
}

export interface SavedViewDefinition {
  base_filters: Record<string, string | boolean>
  base_label: string
  facets: FacetFilters
}

export interface SavedView {
  id: string
  name: string
  filters: SavedViewDefinition
  position: number
  archived: boolean
  created_at: string
  updated_at: string
}


export interface BulkPrincipalMutation {
  principal_id: string
  relation_type: string
  operation: 'add' | 'remove'
}

export interface BulkItemAction {
  item_ids: string[]
  add_context_ids?: string[]
  remove_context_ids?: string[]
  add_tag_ids?: string[]
  remove_tag_ids?: string[]
  principal_mutations?: BulkPrincipalMutation[]
  type?: Item['type']
  state?: Item['state']
  sprint?: {
    included: boolean
    kind: 'focus' | 'optional'
  }
}


export interface PrincipalRef {
  id: string
  kind: PrincipalKind
  name: string
  archived: boolean
}

export interface EffectiveContextRole {
  context_id: string
  context_name: string
  context_kind: ContextKind
  relation_type: string
  inherited: boolean
  via_principal_id: string
  via_principal_name: string
}

export interface EffectivePrincipal {
  principal: PrincipalRef
  ancestor_groups: PrincipalRef[]
  descendant_members: PrincipalRef[]
  context_roles: EffectiveContextRole[]
}


export interface ItemEvent {
  id: string
  item_id: string
  event_type: string
  data: Record<string, any>
  actor_principal_id?: string | null
  actor_name?: string | null
  created_at: string
}


export interface BuildInfo {
  commit: string
  built_at: string
}
