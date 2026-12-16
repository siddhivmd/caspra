<script setup lang="ts">
import { brand } from "../brand";

withDefaults(defineProps<{ size?: "sm" | "lg" }>(), { size: "sm" });
</script>

<template>
  <img
    v-if="brand.logoUrl"
    :src="brand.logoUrl"
    :alt="brand.name"
    :class="size === 'lg' ? 'size-[58px]' : 'size-7'"
    class="rounded-md object-contain"
  />
  <span
    v-else
    aria-hidden="true"
    class="grid place-items-center rounded-md bg-primary font-extrabold text-white"
    :class="size === 'lg' ? 'size-[58px] text-[28px]' : 'size-7 text-[13px]'"
  >
    {{ brand.logoMark }}
  </span>
</template>
