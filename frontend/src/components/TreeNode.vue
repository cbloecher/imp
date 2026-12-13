<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TreeNode } from '../types'

defineOptions({ name: 'ImpTreeNode' })

const props = defineProps<{
  node: TreeNode
  selectedId?: string | null
  level?: number
}>()

const emit = defineEmits<{
  select: [node: TreeNode]
  dropItem: [node: TreeNode, itemId: string]
}>()

const expanded = ref((props.level ?? 0) < 2)
const dragOver = ref(false)

const acceptsItemDrop = computed(() =>
  ['organisation', 'function', 'topic'].includes(props.node.kind),
)

function select(node: TreeNode) {
  emit('select', node)
}

function dragOverItem(event: DragEvent) {
  if (!acceptsItemDrop.value) return
  event.preventDefault()
  dragOver.value = true
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

function dragLeaveItem() {
  dragOver.value = false
}

function dropItem(event: DragEvent) {
  dragOver.value = false
  if (!acceptsItemDrop.value) return
  event.preventDefault()

  const itemId =
    event.dataTransfer?.getData('application/x-imp-item-id') ||
    event.dataTransfer?.getData('text/plain') ||
    ''
  if (itemId) emit('dropItem', props.node, itemId)
}

function childDrop(node: TreeNode, itemId: string) {
  emit('dropItem', node, itemId)
}
</script>

<template>
  <div class="tree-node">
    <button
      class="tree-row"
      :class="{
        selected: selectedId === node.id,
        'drag-target': dragOver && acceptsItemDrop,
      }"
      :style="{ paddingLeft: `${(level ?? 0) * 0.9 + 0.4}rem` }"
      type="button"
      @click="select(node)"
      @dragover="dragOverItem"
      @dragenter="dragOverItem"
      @dragleave="dragLeaveItem"
      @drop="dropItem"
    >
      <span class="tree-toggle" @click.stop="node.children.length && (expanded = !expanded)">
        <i
          v-if="node.children.length"
          class="bi"
          :class="expanded ? 'bi-chevron-down' : 'bi-chevron-right'"
        />
      </span>
      <span class="text-truncate">{{ node.text }}</span>
      <i
        v-if="acceptsItemDrop"
        class="bi bi-box-arrow-in-down text-secondary tree-drop-hint"
        title="Item hierher ziehen"
      />
      <span class="badge rounded-pill text-bg-light ms-auto">{{ node.count }}</span>
    </button>

    <div v-if="expanded">
      <ImpTreeNode
        v-for="child in node.children"
        :key="child.id"
        :node="child"
        :selected-id="selectedId"
        :level="(level ?? 0) + 1"
        @select="select"
        @drop-item="childDrop"
      />
    </div>
  </div>
</template>
