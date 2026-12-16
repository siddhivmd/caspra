<script setup lang="ts">
import { keepPreviousData, useQuery } from "@tanstack/vue-query";
import { ref } from "vue";

import DataState from "../components/DataState.vue";
import SearchField from "../components/SearchField.vue";
import UiButton from "../components/UiButton.vue";
import { arcadeApi, type GuestFilter } from "./api";
import BandStatus from "./BandStatus.vue";
import { inr } from "./format";
import { useDebounced } from "./useDebounced";

const emit = defineEmits<{ picked: [uid: string] }>();

const search = ref("");
const filter = ref<GuestFilter>("all");
const manualUid = ref("");
const term = useDebounced(search);
const guests = useQuery({
  queryKey: ["arcade", "guests", "bands", term, filter],
  queryFn: () =>
    arcadeApi.guests({ q: term.value.trim() || undefined, filter: filter.value, limit: 8 }),
  placeholderData: keepPreviousData,
});

const filters: { value: GuestFilter; label: string }[] = [
  { value: "all", label: "All bands" },
  { value: "low_balance", label: "Low balance" },
  { value: "blocked", label: "Blocked" },
];
</script>

<template>
  <div class="grid gap-3">
    <SearchField v-model="search" placeholder="Child, guardian, phone or band ID" class="!w-full" />
    <div class="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter wristbands">
      <button
        v-for="option in filters"
        :key="option.value"
        type="button"
        role="radio"
        :aria-checked="filter === option.value"
        class="h-7 rounded-full border px-3 text-[11px] font-semibold"
        :class="filter === option.value ? 'border-primary bg-primary text-white' : 'border-line text-muted hover:text-ink'"
        @click="filter = option.value"
      >
        {{ option.label }}
      </button>
    </div>
    <DataState v-if="guests.isPending.value" message="Loading wristbands" />
    <DataState v-else-if="guests.isError.value" kind="error" message="Wristbands could not be loaded" />
    <DataState v-else-if="!guests.data.value?.items.length" kind="empty" message="No wristband matches" />
    <ul v-else class="grid max-h-[260px] gap-1 overflow-y-auto pr-1">
      <li v-for="guest in guests.data.value.items" :key="guest.customer_id">
        <button
          type="button"
          class="flex w-full items-center gap-3 rounded-lg border border-line px-3 py-2 text-left hover:border-primary hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-50"
          :disabled="!guest.wristband"
          @click="guest.wristband && emit('picked', guest.wristband.uid)"
        >
          <span class="grid min-w-0 flex-1">
            <strong class="truncate text-[12px]">{{ guest.child_name || guest.full_name }}</strong>
            <small class="truncate font-mono text-[10px] text-muted">
              {{ guest.wristband?.uid ?? "No wristband" }}
            </small>
          </span>
          <span class="grid justify-items-end gap-0.5">
            <strong class="text-[12px]" :class="guest.low_balance ? 'text-warning' : ''">
              {{ inr(guest.balance_minor) }}
            </strong>
            <BandStatus v-if="guest.wristband?.status !== 'active'" :status="guest.wristband?.status ?? null" />
          </span>
        </button>
      </li>
    </ul>
    <form class="flex gap-2" @submit.prevent="manualUid.trim() && emit('picked', manualUid.trim())">
      <input
        v-model="manualUid"
        aria-label="Wristband ID"
        placeholder="Or type a band ID, e.g. AOS-1A2B3C4D"
        class="h-9 min-w-0 flex-1 rounded-md border border-line-strong px-3 font-mono text-[12px] uppercase outline-none focus:border-primary"
      />
      <UiButton type="submit" variant="secondary" :disabled="!manualUid.trim()">Scan</UiButton>
    </form>
  </div>
</template>
