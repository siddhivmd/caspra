<script setup lang="ts">
import QRCode from "qrcode";
import { ref, watchEffect } from "vue";

const props = withDefaults(defineProps<{ value: string; label?: string }>(), {
  label: "QR code",
});

const svg = ref("");

watchEffect(async () => {
  // SVG markup generated locally from our own data; no user HTML is injected.
  svg.value = await QRCode.toString(props.value, {
    type: "svg",
    margin: 1,
    errorCorrectionLevel: "M",
    color: { dark: "#111827", light: "#ffffff" },
  });
});
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -->
  <div role="img" :aria-label="label" class="[&>svg]:block [&>svg]:size-full" v-html="svg" />
</template>
