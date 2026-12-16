<script setup lang="ts">
import {
  RiBasketballLine,
  RiBearSmileLine,
  RiCoinsLine,
  RiCrosshair2Line,
  RiGamepadLine,
  RiGlassesLine,
  RiSteering2Line,
} from "@remixicon/vue";
import { computed, type Component } from "vue";

const props = defineProps<{ category: string; imageUrl?: string | null; name: string }>();

const art: Record<string, { icon: Component; gradient: string }> = {
  racing: { icon: RiSteering2Line, gradient: "from-[#f97316] to-[#dc2626]" },
  shooting: { icon: RiCrosshair2Line, gradient: "from-[#334155] to-[#0f172a]" },
  sports: { icon: RiBasketballLine, gradient: "from-[#22c55e] to-[#0d9488]" },
  redemption: { icon: RiCoinsLine, gradient: "from-[#facc15] to-[#f59e0b]" },
  kiddie: { icon: RiBearSmileLine, gradient: "from-[#f472b6] to-[#a855f7]" },
  vr: { icon: RiGlassesLine, gradient: "from-[#6366f1] to-[#06b6d4]" },
  classic: { icon: RiGamepadLine, gradient: "from-[#64748b] to-[#475569]" },
};
const view = computed(() => art[props.category] ?? art.classic);
</script>

<template>
  <img
    v-if="imageUrl"
    :src="imageUrl"
    :alt="name"
    class="size-full object-cover"
    loading="lazy"
  />
  <div
    v-else
    class="relative grid size-full place-items-center overflow-hidden bg-gradient-to-br text-white"
    :class="view.gradient"
    aria-hidden="true"
  >
    <component :is="view.icon" class="size-12 opacity-90 drop-shadow" />
    <component :is="view.icon" class="absolute -bottom-4 -right-4 size-24 opacity-15" />
  </div>
</template>
