<script setup lang="ts">
import {
  RiBankCardLine,
  RiCashLine,
  RiQrCodeLine,
} from "@remixicon/vue";
import { useMutation, useQuery } from "@tanstack/vue-query";
import { computed, ref, watch } from "vue";

import { ApiError } from "../api/client";
import DataState from "../components/DataState.vue";
import UiButton from "../components/UiButton.vue";
import { arcadeApi, type GuestDetail, type PaymentMethod, type RechargeOut } from "./api";
import { inr } from "./format";

const props = defineProps<{ guest: GuestDetail }>();
const emit = defineEmits<{ created: [recharge: RechargeOut] }>();

const packs = useQuery({ queryKey: ["arcade", "packs"], queryFn: () => arcadeApi.packs() });
const choice = ref<string | "custom" | null>(null);
const customRupees = ref("");
const method = ref<PaymentMethod>("upi");
const error = ref("");

const methods: { value: PaymentMethod; label: string; icon: typeof RiCashLine }[] = [
  { value: "cash", label: "Cash", icon: RiCashLine },
  { value: "card", label: "Card", icon: RiBankCardLine },
  { value: "upi", label: "UPI", icon: RiQrCodeLine },
];

// Default to the highlighted pack once packs load, and reset after each guest change.
watch(
  [() => packs.data.value, () => props.guest.customer_id],
  ([list]) => {
    choice.value = list?.find((pack) => pack.highlight)?.id ?? list?.[0]?.id ?? null;
    customRupees.value = "";
    error.value = "";
  },
  { immediate: true },
);

const selectedPack = computed(() => packs.data.value?.find((pack) => pack.id === choice.value));
const amountMinor = computed(() => {
  if (selectedPack.value) return selectedPack.value.price_minor;
  const rupees = Number(customRupees.value);
  return Number.isFinite(rupees) && rupees > 0 ? Math.round(rupees * 100) : 0;
});
const creditMinor = computed(() => amountMinor.value + (selectedPack.value?.bonus_minor ?? 0));

const recharge = useMutation({
  mutationFn: () =>
    arcadeApi.createRecharge({
      customer_id: props.guest.customer_id,
      payment_method: method.value,
      ...(selectedPack.value
        ? { pack_id: selectedPack.value.id }
        : { amount_minor: amountMinor.value }),
    }),
  onSuccess: (created) => emit("created", created),
  onError: (caught) => {
    error.value = caught instanceof ApiError ? caught.message : "The recharge could not be created";
  },
});

function submit() {
  error.value = "";
  if (amountMinor.value < 100) {
    error.value = "Enter an amount of at least ₹1";
    return;
  }
  recharge.mutate();
}
</script>

<template>
  <section class="grid gap-4 rounded-xl border border-line bg-white p-4">
    <div class="flex items-center justify-between">
      <h3 class="text-[14px] font-bold">Recharge</h3>
      <span class="text-[11px] text-muted">Bonus credit is added automatically</span>
    </div>

    <DataState v-if="packs.isPending.value" message="Loading recharge packs" />
    <DataState
      v-else-if="packs.isError.value"
      kind="error"
      message="Recharge packs could not be loaded"
      retry
      @retry="packs.refetch()"
    />
    <div v-else class="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-5">
      <button
        v-for="pack in packs.data.value"
        :key="pack.id"
        type="button"
        class="relative grid gap-0.5 rounded-lg border-2 px-3 py-3 text-left transition-colors"
        :class="choice === pack.id ? 'border-primary bg-primary/5' : 'border-line hover:border-line-strong'"
        :aria-pressed="choice === pack.id"
        @click="choice = pack.id"
      >
        <span
          v-if="pack.highlight"
          class="absolute -top-2 right-2 rounded-full bg-primary px-1.5 text-[9px] font-bold uppercase tracking-wide text-white"
        >
          Popular
        </span>
        <span class="text-[11px] font-semibold text-muted">{{ pack.name }}</span>
        <strong class="text-[18px] leading-tight">{{ inr(pack.price_minor) }}</strong>
        <span v-if="pack.bonus_minor" class="text-[11px] font-semibold text-success">
          +{{ inr(pack.bonus_minor) }} bonus
        </span>
        <span v-else class="text-[11px] text-muted">No bonus</span>
      </button>
      <button
        type="button"
        class="grid gap-1 rounded-lg border-2 px-3 py-3 text-left transition-colors"
        :class="choice === 'custom' ? 'border-primary bg-primary/5' : 'border-line hover:border-line-strong'"
        :aria-pressed="choice === 'custom'"
        @click="choice = 'custom'"
      >
        <span class="text-[11px] font-semibold text-muted">Custom</span>
        <label class="flex items-center gap-1 text-[18px] font-bold">
          ₹
          <input
            v-model="customRupees"
            type="number"
            min="1"
            step="1"
            inputmode="numeric"
            aria-label="Custom amount in rupees"
            placeholder="0"
            class="w-full min-w-0 border-0 bg-transparent p-0 text-[18px] font-bold outline-none"
            @focus="choice = 'custom'"
          />
        </label>
      </button>
    </div>

    <div class="grid gap-2">
      <span class="text-[12px] font-semibold">Payment method</span>
      <div class="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Payment method">
        <button
          v-for="option in methods"
          :key="option.value"
          type="button"
          role="radio"
          :aria-checked="method === option.value"
          class="flex h-11 items-center justify-center gap-2 rounded-lg border-2 text-[13px] font-semibold transition-colors"
          :class="method === option.value ? 'border-primary bg-primary/5 text-primary' : 'border-line text-ink hover:border-line-strong'"
          @click="method = option.value"
        >
          <component :is="option.icon" aria-hidden="true" class="size-[18px]" />
          {{ option.label }}
        </button>
      </div>
    </div>

    <div class="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-subtle px-4 py-3">
      <div class="grid">
        <span class="text-[11px] text-muted">Guest gets</span>
        <strong class="text-[18px]">{{ inr(creditMinor) }} credit</strong>
      </div>
      <UiButton
        class="h-11 min-w-[180px] text-[14px]"
        :disabled="recharge.isPending.value || amountMinor === 0"
        @click="submit"
      >
        {{
          recharge.isPending.value
            ? "Processing..."
            : method === "upi"
              ? `Show UPI QR · ${inr(amountMinor)}`
              : `Collect ${inr(amountMinor)}`
        }}
      </UiButton>
    </div>
    <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
  </section>
</template>
