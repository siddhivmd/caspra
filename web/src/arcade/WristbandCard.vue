<script setup lang="ts">
import { brand } from "../brand";
import QrCode from "./QrCode.vue";

defineProps<{
  uid: string;
  guestName?: string | null;
  childName?: string | null;
  issuedAt?: string | null;
}>();
</script>

<template>
  <!-- Sized like a printed wristband strip: 250mm x 25mm on paper, scaled down on screen. -->
  <div
    class="wristband flex h-[96px] w-full max-w-[640px] items-stretch overflow-hidden rounded-[14px] border-2 border-primary bg-white text-ink"
  >
    <div class="flex w-[34%] min-w-0 flex-col justify-center gap-0.5 bg-primary px-4 text-white">
      <strong class="truncate text-[15px] leading-tight">{{ brand.venueName }}</strong>
      <span class="text-[10px] uppercase tracking-[0.12em] text-white/75">
        Powered by {{ brand.name }}
      </span>
    </div>
    <div class="flex min-w-0 flex-1 flex-col justify-center px-4">
      <strong class="truncate text-[16px] leading-tight">{{ childName || guestName || "Guest" }}</strong>
      <span v-if="childName && guestName" class="truncate text-[11px] text-muted">
        Guardian: {{ guestName }}
      </span>
      <span class="mt-1 font-mono text-[12px] font-semibold tracking-wider">{{ uid }}</span>
    </div>
    <div class="grid w-[96px] shrink-0 place-items-center border-l border-dashed border-line-strong p-1.5">
      <QrCode :value="uid" :label="`Wristband QR ${uid}`" class="size-[80px]" />
    </div>
  </div>
</template>
