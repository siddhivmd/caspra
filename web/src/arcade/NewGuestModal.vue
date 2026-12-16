<script setup lang="ts">
import { useMutation, useQueryClient } from "@tanstack/vue-query";
import { reactive, ref, watch } from "vue";

import { ApiError } from "../api/client";
import FormField from "../components/FormField.vue";
import UiButton from "../components/UiButton.vue";
import UiModal from "../components/UiModal.vue";
import { arcadeApi, type GuestDetail } from "./api";

const props = defineProps<{ open: boolean }>();
const emit = defineEmits<{ close: []; created: [guest: GuestDetail] }>();

const blank = () => ({ full_name: "", phone: "", child_name: "", email: "", issue_wristband: true });
const form = reactive(blank());
const error = ref("");
const queryClient = useQueryClient();

watch(
  () => props.open,
  (open) => {
    if (open) {
      Object.assign(form, blank());
      error.value = "";
    }
  },
);

const create = useMutation({
  mutationFn: () => {
    const digits = form.phone.replace(/\D/g, "");
    const phone = digits.length === 10 ? `+91${digits}` : form.phone.trim();
    return arcadeApi.createGuest({
      full_name: form.full_name.trim(),
      phone,
      child_name: form.child_name.trim() || null,
      email: form.email.trim() || null,
      issue_wristband: form.issue_wristband,
    });
  },
  onSuccess: async (guest) => {
    await queryClient.invalidateQueries({ queryKey: ["arcade", "guests"] });
    emit("created", guest);
  },
  onError: (caught) => {
    error.value =
      caught instanceof ApiError ? caught.message : "The guest could not be registered";
  },
});
</script>

<template>
  <UiModal title="Register a guest" :open="open" @close="$emit('close')">
    <form id="new-guest" class="grid gap-4" @submit.prevent="create.mutate()">
      <div class="grid grid-cols-2 gap-3 max-[520px]:grid-cols-1">
        <FormField label="Guardian name">
          <input v-model="form.full_name" required minlength="2" autocomplete="off" placeholder="Priya Sharma" />
        </FormField>
        <FormField label="Mobile number" hint="10 digits; +91 is added for you">
          <input
            v-model="form.phone"
            required
            inputmode="tel"
            minlength="6"
            autocomplete="off"
            placeholder="98200 12345"
          />
        </FormField>
      </div>
      <FormField label="Child's name" hint="Printed on the wristband. Optional.">
        <input v-model="form.child_name" autocomplete="off" placeholder="Aanya" />
      </FormField>
      <FormField label="Email" hint="For digital receipts. Optional.">
        <input v-model="form.email" type="email" autocomplete="off" />
      </FormField>
      <label class="flex items-center gap-2.5 text-[12px] font-semibold">
        <input v-model="form.issue_wristband" type="checkbox" class="size-4 accent-primary" />
        Issue a QR wristband now
      </label>
      <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <UiButton variant="secondary" type="button" @click="$emit('close')">Cancel</UiButton>
      <UiButton form="new-guest" type="submit" :disabled="create.isPending.value">
        {{ create.isPending.value ? "Registering..." : "Register guest" }}
      </UiButton>
    </template>
  </UiModal>
</template>
