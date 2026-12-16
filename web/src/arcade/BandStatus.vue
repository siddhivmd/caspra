<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ status: string | null }>();

const view = computed(() => {
  switch (props.status) {
    case "active":
      return { label: "Band active", tone: "bg-success-soft text-success" };
    case "blocked":
      return { label: "Band blocked", tone: "bg-danger-soft text-danger" };
    case "lost":
      return { label: "Band lost", tone: "bg-warning-soft text-warning" };
    default:
      return { label: "No band", tone: "bg-subtle text-muted" };
  }
});
</script>

<template>
  <span class="inline-flex h-5 items-center rounded-full px-2 text-[10px] font-semibold" :class="view.tone">
    {{ view.label }}
  </span>
</template>
