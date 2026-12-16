<script setup lang="ts">
import { printJob } from "./print";
import ReceiptCard from "./ReceiptCard.vue";
import WristbandCard from "./WristbandCard.vue";
</script>

<template>
  <Teleport to="body">
    <div
      v-if="printJob"
      id="print-root"
      :class="printJob.kind === 'wristband' ? 'print-wristband' : 'print-receipt'"
    >
      <WristbandCard
        v-if="printJob.kind === 'wristband'"
        :uid="printJob.uid"
        :guest-name="printJob.guestName"
        :child-name="printJob.childName"
      />
      <ReceiptCard v-else :recharge="printJob.recharge" />
    </div>
  </Teleport>
</template>
