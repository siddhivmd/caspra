<script setup lang="ts">
import { RiArrowLeftSLine, RiArrowRightSLine } from "@remixicon/vue";
import { keepPreviousData, useQuery } from "@tanstack/vue-query";
import { computed, ref, watch } from "vue";

import { arcadeApi, type GuestFilter } from "../../arcade/api";
import BandStatus from "../../arcade/BandStatus.vue";
import { count, dateTime, inr, phone } from "../../arcade/format";
import { useDebounced } from "../../arcade/useDebounced";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";
import SearchField from "../../components/SearchField.vue";
import UiButton from "../../components/UiButton.vue";

const PAGE = 20;
const search = ref("");
const term = useDebounced(search);
const filter = ref<GuestFilter>("all");
const offset = ref(0);
watch([term, filter], () => (offset.value = 0));

const guests = useQuery({
  queryKey: ["arcade", "guests", "list", term, filter, offset],
  queryFn: () =>
    arcadeApi.guests({
      q: term.value.trim() || undefined,
      filter: filter.value,
      limit: PAGE,
      offset: offset.value,
    }),
  placeholderData: keepPreviousData,
});
const total = computed(() => guests.data.value?.total ?? 0);
const filters: { value: GuestFilter; label: string }[] = [
  { value: "all", label: "All guests" },
  { value: "low_balance", label: "Low balance" },
  { value: "blocked", label: "Blocked bands" },
];
</script>

<template>
  <div>
    <PageHeader title="Guests" description="Every registered family, their wristband and balance." />
    <section class="grid gap-3 rounded-xl border border-line bg-white p-4">
      <div class="flex flex-wrap items-center gap-2">
        <SearchField v-model="search" placeholder="Name, phone, child or band ID" />
        <div class="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter guests">
          <button
            v-for="option in filters"
            :key="option.value"
            type="button"
            role="radio"
            :aria-checked="filter === option.value"
            class="h-8 rounded-full border px-3.5 text-[12px] font-semibold"
            :class="filter === option.value ? 'border-primary bg-primary text-white' : 'border-line text-muted hover:text-ink'"
            @click="filter = option.value"
          >
            {{ option.label }}
          </button>
        </div>
        <span v-if="guests.data.value" class="ml-auto text-[12px] text-muted">{{ count(total) }} guests</span>
      </div>

      <DataState v-if="guests.isPending.value" message="Loading guests" />
      <DataState v-else-if="guests.isError.value" kind="error" message="Guests could not be loaded" retry @retry="guests.refetch()" />
      <DataState v-else-if="!guests.data.value?.items.length" kind="empty" message="No guests match this search" />
      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[720px] text-left text-[12px]">
          <thead class="border-b border-line text-[11px] uppercase tracking-wide text-muted">
            <tr>
              <th class="py-2 pr-3 font-semibold">Guest</th>
              <th class="py-2 pr-3 font-semibold">Child</th>
              <th class="py-2 pr-3 font-semibold">Phone</th>
              <th class="py-2 pr-3 font-semibold">Wristband</th>
              <th class="py-2 pr-3 text-right font-semibold">Balance</th>
              <th class="py-2 font-semibold">Registered</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            <tr v-for="guest in guests.data.value.items" :key="guest.customer_id" class="hover:bg-subtle">
              <td class="py-2.5 pr-3">
                <RouterLink :to="`/arcade/guests/${guest.customer_id}`" class="font-semibold text-primary hover:underline">
                  {{ guest.full_name }}
                </RouterLink>
              </td>
              <td class="py-2.5 pr-3">{{ guest.child_name ?? "-" }}</td>
              <td class="py-2.5 pr-3 whitespace-nowrap">{{ phone(guest.phone) }}</td>
              <td class="py-2.5 pr-3">
                <span class="flex items-center gap-2">
                  <span class="font-mono text-[11px] text-muted">{{ guest.wristband?.uid ?? "" }}</span>
                  <BandStatus :status="guest.wristband?.status ?? null" />
                </span>
              </td>
              <td class="py-2.5 pr-3 text-right font-semibold" :class="guest.low_balance ? 'text-warning' : ''">
                {{ inr(guest.balance_minor) }}
              </td>
              <td class="py-2.5 whitespace-nowrap text-muted">{{ dateTime(guest.created_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="total > PAGE" class="flex items-center justify-end gap-2">
        <span class="text-[12px] text-muted">
          {{ offset + 1 }}–{{ Math.min(offset + PAGE, total) }} of {{ count(total) }}
        </span>
        <UiButton variant="secondary" :icon="RiArrowLeftSLine" :disabled="offset === 0" @click="offset -= PAGE">
          Previous
        </UiButton>
        <UiButton variant="secondary" :icon="RiArrowRightSLine" :disabled="offset + PAGE >= total" @click="offset += PAGE">
          Next
        </UiButton>
      </div>
    </section>
  </div>
</template>
