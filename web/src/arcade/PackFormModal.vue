<script setup lang="ts">
import { useMutation, useQueryClient } from "@tanstack/vue-query";
import { computed, reactive, ref, watch } from "vue";

import { ApiError } from "../api/client";
import FormField from "../components/FormField.vue";
import UiButton from "../components/UiButton.vue";
import UiModal from "../components/UiModal.vue";
import { arcadeApi, type PackOut } from "./api";
import { inr } from "./format";

const props = defineProps<{ open: boolean; pack: PackOut | null }>();
const emit = defineEmits<{ close: [] }>();
const queryClient = useQueryClient();

const form = reactive({ name: "", price: "", bonus: "0", highlight: false, active: true });
const error = ref("");

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    error.value = "";
    const p = props.pack;
    Object.assign(form, {
      name: p?.name ?? "",
      price: p ? String(p.price_minor / 100) : "",
      bonus: p ? String(p.bonus_minor / 100) : "0",
      highlight: p?.highlight ?? false,
      active: p?.active ?? true,
    });
  },
);

const priceMinor = computed(() => Math.round(Number(form.price || 0) * 100));
const bonusMinor = computed(() => Math.round(Number(form.bonus || 0) * 100));

const save = useMutation({
  mutationFn: () => {
    const payload = {
      name: form.name.trim(),
      price_minor: priceMinor.value,
      bonus_minor: bonusMinor.value,
      highlight: form.highlight,
      active: form.active,
    };
    return props.pack ? arcadeApi.updatePack(props.pack.id, payload) : arcadeApi.createPack({ ...payload, sort_order: 999 });
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["arcade", "packs"] });
    emit("close");
  },
  onError: (caught) => {
    error.value = caught instanceof ApiError ? caught.message : "The pack could not be saved";
  },
});

function submit() {
  if (priceMinor.value < 100 || bonusMinor.value < 0) {
    error.value = "Enter a price of at least ₹1 and a bonus of ₹0 or more";
    return;
  }
  save.mutate();
}
</script>

<template>
  <UiModal :title="pack ? 'Edit recharge pack' : 'New recharge pack'" :open="open" width="sm" @close="emit('close')">
    <form id="pack-form" class="grid gap-4" @submit.prevent="submit">
      <FormField label="Pack name">
        <input v-model="form.name" required minlength="2" maxlength="80" placeholder="Weekend Special" />
      </FormField>
      <div class="grid grid-cols-2 gap-3">
        <FormField label="Guest pays (₹)">
          <input v-model="form.price" type="number" min="1" step="1" required />
        </FormField>
        <FormField label="Bonus credit (₹)">
          <input v-model="form.bonus" type="number" min="0" step="1" required />
        </FormField>
      </div>
      <p class="rounded-lg bg-subtle px-3 py-2 text-[12px]">
        Guest gets <strong>{{ inr(priceMinor + bonusMinor) }}</strong> of play credit. Bonus is
        booked as promotional credit, never as sales.
      </p>
      <label class="flex items-center gap-2.5 text-[12px] font-semibold">
        <input v-model="form.highlight" type="checkbox" class="size-4 accent-primary" />
        Mark as “Popular” at the counter
      </label>
      <label class="flex items-center gap-2.5 text-[12px] font-semibold">
        <input v-model="form.active" type="checkbox" class="size-4 accent-primary" />
        On sale
      </label>
      <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <UiButton variant="secondary" type="button" @click="emit('close')">Cancel</UiButton>
      <UiButton form="pack-form" type="submit" :disabled="save.isPending.value">
        {{ save.isPending.value ? "Saving..." : "Save pack" }}
      </UiButton>
    </template>
  </UiModal>
</template>
