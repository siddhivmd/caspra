<script setup lang="ts">
import { RiUserAddLine } from "@remixicon/vue";
import { keepPreviousData, useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";

import DataState from "../components/DataState.vue";
import SearchField from "../components/SearchField.vue";
import UiButton from "../components/UiButton.vue";
import { arcadeApi } from "./api";
import BandStatus from "./BandStatus.vue";
import { inr, phone } from "./format";
import { useDebounced } from "./useDebounced";

defineProps<{ selectedId?: string | null; canCreate?: boolean }>();
defineEmits<{ select: [id: string]; create: [] }>();

const search = ref("");
const term = useDebounced(search);
const guests = useQuery({
  queryKey: ["arcade", "guests", "picker", term],
  queryFn: () => arcadeApi.guests({ q: term.value.trim() || undefined, limit: 8 }),
  placeholderData: keepPreviousData,
});
const heading = computed(() => (term.value.trim() ? "Matching guests" : "Recently registered"));
</script>

<template>
  <section class="grid gap-3 rounded-xl border border-line bg-white p-4">
    <div class="flex items-center gap-2">
      <SearchField
        v-model="search"
        placeholder="Name, phone, child or band ID"
        class="!w-auto flex-1"
      />
      <UiButton v-if="canCreate" :icon="RiUserAddLine" @click="$emit('create')">New guest</UiButton>
    </div>
    <p class="text-[11px] font-semibold uppercase tracking-wide text-muted">{{ heading }}</p>
    <DataState v-if="guests.isPending.value" message="Looking up guests" />
    <DataState
      v-else-if="guests.isError.value"
      kind="error"
      message="Guests could not be loaded"
      retry
      @retry="guests.refetch()"
    />
    <DataState
      v-else-if="!guests.data.value?.items.length"
      kind="empty"
      :message="term ? `No guest matches “${term}”. Register them as a new guest.` : 'No guests yet'"
    />
    <ul v-else class="grid gap-1.5">
      <li v-for="guest in guests.data.value.items" :key="guest.customer_id">
        <button
          type="button"
          class="flex w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors"
          :class="
            selectedId === guest.customer_id
              ? 'border-primary bg-primary/5'
              : 'border-line hover:border-line-strong hover:bg-subtle'
          "
          @click="$emit('select', guest.customer_id)"
        >
          <span
            class="grid size-9 shrink-0 place-items-center rounded-full bg-primary/10 text-[13px] font-bold text-primary"
            aria-hidden="true"
          >
            {{ (guest.child_name || guest.full_name || "G").slice(0, 1) }}
          </span>
          <span class="grid min-w-0 flex-1">
            <strong class="truncate text-[13px]">{{ guest.full_name }}</strong>
            <small class="truncate text-[11px] text-muted">
              {{ guest.child_name ? `${guest.child_name} · ` : "" }}{{ phone(guest.phone) }}
            </small>
          </span>
          <span class="grid justify-items-end gap-0.5">
            <strong
              class="text-[13px]"
              :class="guest.low_balance ? 'text-warning' : 'text-ink'"
            >
              {{ inr(guest.balance_minor) }}
            </strong>
            <BandStatus :status="guest.wristband?.status ?? null" />
          </span>
        </button>
      </li>
    </ul>
  </section>
</template>
