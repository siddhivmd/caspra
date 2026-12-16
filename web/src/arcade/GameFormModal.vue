<script setup lang="ts">
import { useMutation, useQueryClient } from "@tanstack/vue-query";
import { computed, reactive, ref, watch } from "vue";

import { ApiError } from "../api/client";
import FormField from "../components/FormField.vue";
import UiButton from "../components/UiButton.vue";
import UiModal from "../components/UiModal.vue";
import { arcadeApi, type GameCategory, type GameOut } from "./api";
import { CATEGORY_LABELS } from "./format";
import GameArt from "./GameArt.vue";

const props = defineProps<{ open: boolean; game: GameOut | null }>();
const emit = defineEmits<{ close: [] }>();
const queryClient = useQueryClient();

const blank = () => ({
  name: "",
  category: "racing" as GameCategory,
  price: "",
  description: "",
  image_url: "",
  enabled: true,
});
const form = reactive(blank());
const error = ref("");
const editing = computed(() => props.game !== null);

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    error.value = "";
    const g = props.game;
    Object.assign(
      form,
      g
        ? {
            name: g.name,
            category: g.category,
            price: String(g.price_minor / 100),
            description: g.description ?? "",
            image_url: g.image_url ?? "",
            enabled: g.enabled,
          }
        : blank(),
    );
  },
);

const save = useMutation({
  mutationFn: () => {
    const payload = {
      name: form.name.trim(),
      category: form.category,
      price_minor: Math.round(Number(form.price) * 100),
      description: form.description.trim() || null,
      image_url: form.image_url.trim() || null,
      enabled: form.enabled,
    };
    return props.game ? arcadeApi.updateGame(props.game.id, payload) : arcadeApi.createGame({ ...payload, sort_order: 999 });
  },
  onSuccess: async () => {
    await queryClient.invalidateQueries({ queryKey: ["arcade", "games"] });
    emit("close");
  },
  onError: (caught) => {
    error.value = caught instanceof ApiError ? caught.message : "The game could not be saved";
  },
});

function submit() {
  const price = Number(form.price);
  if (!Number.isFinite(price) || price < 1) {
    error.value = "Price per play must be at least ₹1";
    return;
  }
  save.mutate();
}
</script>

<template>
  <UiModal :title="editing ? 'Edit game' : 'Add a game'" :open="open" @close="emit('close')">
    <form id="game-form" class="grid gap-4" @submit.prevent="submit">
      <div class="flex items-center gap-3">
        <div class="size-16 shrink-0 overflow-hidden rounded-lg">
          <GameArt :category="form.category" :image-url="form.image_url || null" :name="form.name" />
        </div>
        <p class="text-[12px] text-muted">
          {{
            editing
              ? "Changes apply on the floor straight away."
              : "A simulated reader with its own signing key is created for the game."
          }}
        </p>
      </div>
      <FormField label="Game name">
        <input v-model="form.name" required minlength="2" maxlength="120" placeholder="Speed Boat Rush" />
      </FormField>
      <div class="grid grid-cols-2 gap-3">
        <FormField label="Category">
          <select v-model="form.category">
            <option v-for="(label, key) in CATEGORY_LABELS" :key="key" :value="key">{{ label }}</option>
          </select>
        </FormField>
        <FormField label="Price per play (₹)">
          <input v-model="form.price" type="number" min="1" step="1" inputmode="numeric" required placeholder="80" />
        </FormField>
      </div>
      <FormField label="Short description" hint="Shown to staff on the floor. Optional.">
        <input v-model="form.description" maxlength="300" placeholder="Twin-seat racer, 3 tracks" />
      </FormField>
      <FormField label="Image URL" hint="Leave empty to use the category artwork.">
        <input v-model="form.image_url" type="url" maxlength="500" placeholder="https://..." />
      </FormField>
      <label class="flex items-center gap-2.5 text-[12px] font-semibold">
        <input v-model="form.enabled" type="checkbox" class="size-4 accent-primary" />
        Open for play
      </label>
      <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <UiButton variant="secondary" type="button" @click="emit('close')">Cancel</UiButton>
      <UiButton form="game-form" type="submit" :disabled="save.isPending.value">
        {{ save.isPending.value ? "Saving..." : editing ? "Save changes" : "Add game" }}
      </UiButton>
    </template>
  </UiModal>
</template>
