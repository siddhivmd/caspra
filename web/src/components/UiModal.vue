<script setup lang="ts">
import { RiCloseLine } from "@remixicon/vue";
import { onBeforeUnmount, watch } from "vue";

import IconButton from "./IconButton.vue";

const props = withDefaults(
  defineProps<{ title: string; open: boolean; width?: "sm" | "md" | "lg" }>(),
  { width: "md" },
);
const emit = defineEmits<{ close: [] }>();

const widths = { sm: "max-w-[400px]", md: "max-w-[520px]", lg: "max-w-[760px]" };

function onKey(event: KeyboardEvent) {
  if (event.key === "Escape") emit("close");
}

watch(
  () => props.open,
  (open) => {
    if (open) document.addEventListener("keydown", onKey);
    else document.removeEventListener("keydown", onKey);
  },
  { immediate: true },
);
onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="no-print fixed inset-0 z-50 grid place-items-center overflow-y-auto p-4">
      <button
        class="fixed inset-0 border-0 bg-black/40"
        aria-label="Close dialog"
        @click="$emit('close')"
      />
      <section
        class="relative z-10 w-full animate-[modal-in_160ms_ease-out] rounded-xl border border-line bg-white shadow-panel"
        :class="widths[width]"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
      >
        <header class="flex h-14 items-center justify-between border-b border-line pl-5 pr-3">
          <h2 class="text-[15px] font-bold text-ink">{{ title }}</h2>
          <IconButton label="Close" :icon="RiCloseLine" @click="$emit('close')" />
        </header>
        <div class="p-5">
          <slot />
        </div>
        <footer v-if="$slots.footer" class="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3.5">
          <slot name="footer" />
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style>
@keyframes modal-in {
  from {
    opacity: 0;
    transform: translateY(8px) scale(0.98);
  }
}
</style>
