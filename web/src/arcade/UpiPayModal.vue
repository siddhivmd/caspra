<script setup lang="ts">
import { RiShieldCheckLine } from "@remixicon/vue";
import { useMutation } from "@tanstack/vue-query";
import { ref } from "vue";

import { ApiError } from "../api/client";
import UiButton from "../components/UiButton.vue";
import UiModal from "../components/UiModal.vue";
import { arcadeApi, type RechargeOut } from "./api";
import { inr } from "./format";
import QrCode from "./QrCode.vue";

const props = withDefaults(
  defineProps<{ recharge: RechargeOut | null; title?: string; via?: "counter" | "reader" }>(),
  { title: undefined, via: "counter" },
);
const emit = defineEmits<{ paid: [recharge: RechargeOut]; close: [] }>();
const error = ref("");

const onError = (caught: unknown) => {
  error.value = caught instanceof ApiError ? caught.message : "The payment could not be updated";
};
// MOCK: stands in for the payment gateway's callback. No real money moves.
const markPaid = useMutation({
  mutationFn: (id: string) =>
    props.via === "reader" ? arcadeApi.readerTopupPaid(id) : arcadeApi.markPaidMock(id),
  onSuccess: (paid) => {
    error.value = "";
    emit("paid", paid);
  },
  onError,
});
const cancel = useMutation({
  mutationFn: (id: string) =>
    props.via === "reader" ? arcadeApi.readerTopupCancel(id) : arcadeApi.cancelRecharge(id),
  onSuccess: () => {
    error.value = "";
    emit("close");
  },
  onError,
});
</script>

<template>
  <UiModal
    :title="title ?? 'Scan to pay with UPI'"
    :open="props.recharge !== null"
    width="sm"
    @close="props.recharge && cancel.mutate(props.recharge.id)"
  >
    <div v-if="props.recharge" class="grid justify-items-center gap-3 text-center">
      <div class="rounded-xl border border-line p-3">
        <QrCode
          :value="props.recharge.mock_upi_payload ?? props.recharge.receipt_no"
          label="UPI payment QR (mock)"
          class="size-[200px]"
        />
      </div>
      <strong class="text-[24px]">{{ inr(props.recharge.paid_minor) }}</strong>
      <p class="text-[12px] text-muted">
        {{ props.recharge.customer_name }}<span v-if="props.recharge.child_name"> · {{ props.recharge.child_name }}</span>
        <br />
        Ref {{ props.recharge.mock_upi_ref }}
      </p>
      <p class="flex items-center gap-2 text-[12px] font-semibold text-warning">
        <span class="size-2 animate-pulse rounded-full bg-warning" aria-hidden="true" />
        Waiting for payment
      </p>
      <p class="flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2 text-left text-[11px] text-warning">
        <RiShieldCheckLine aria-hidden="true" class="mt-0.5 size-4 shrink-0" />
        Demo mode: this is a mock UPI QR and no money moves. Use “Mark paid” to simulate the
        payment confirmation.
      </p>
      <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
    </div>
    <template #footer>
      <UiButton
        variant="secondary"
        :disabled="cancel.isPending.value || markPaid.isPending.value"
        @click="props.recharge && cancel.mutate(props.recharge.id)"
      >
        Cancel payment
      </UiButton>
      <UiButton
        :disabled="markPaid.isPending.value || cancel.isPending.value"
        @click="props.recharge && markPaid.mutate(props.recharge.id)"
      >
        {{ markPaid.isPending.value ? "Confirming..." : "Mark paid (mock)" }}
      </UiButton>
    </template>
  </UiModal>
</template>
