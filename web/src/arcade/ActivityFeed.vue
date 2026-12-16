<script setup lang="ts">
import { RiCheckboxCircleFill, RiCloseCircleFill } from "@remixicon/vue";
import { useQuery } from "@tanstack/vue-query";
import { onBeforeUnmount, ref } from "vue";

import DataState from "../components/DataState.vue";
import { arcadeApi } from "./api";
import { ago, inr } from "./format";

const props = withDefaults(defineProps<{ limit?: number; gameId?: string }>(), {
  limit: 20,
  gameId: undefined,
});

const plays = useQuery({
  queryKey: ["arcade", "plays", "feed", props.limit, props.gameId],
  queryFn: () => arcadeApi.plays({ limit: props.limit, game_id: props.gameId }),
  refetchInterval: 4_000,
});

// Re-render relative times ("2 min ago") without refetching.
const now = ref(Date.now());
const ticker = setInterval(() => (now.value = Date.now()), 15_000);
onBeforeUnmount(() => clearInterval(ticker));

const REASONS: Record<string, string> = {
  insufficient_funds: "Low balance",
  card_blocked: "Band blocked",
  card_unknown: "Unknown band",
  card_unassigned: "Band not linked",
  game_disabled: "Game off",
  reader_offline: "Reader offline",
  duplicate_scan: "Double tap ignored",
};
</script>

<template>
  <section class="grid content-start gap-3 rounded-xl border border-line bg-white p-4">
    <div class="flex items-center justify-between">
      <h3 class="text-[14px] font-bold">Live activity</h3>
      <span class="flex items-center gap-1.5 text-[11px] font-semibold text-success">
        <span class="relative flex size-2">
          <span class="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" />
          <span class="relative inline-flex size-2 rounded-full bg-success" />
        </span>
        Live
      </span>
    </div>
    <DataState v-if="plays.isPending.value" message="Connecting to the floor" />
    <DataState v-else-if="plays.isError.value" kind="error" message="Activity could not be loaded" />
    <DataState v-else-if="!plays.data.value?.items.length" kind="empty" message="No plays yet today" />
    <TransitionGroup v-else tag="ul" name="feed" class="grid gap-1">
      <li
        v-for="play in plays.data.value.items"
        :key="play.id"
        class="flex items-center gap-2.5 rounded-lg px-1.5 py-1.5"
      >
        <RiCheckboxCircleFill
          v-if="play.status === 'started'"
          aria-label="Started"
          class="size-[18px] shrink-0 text-success"
        />
        <RiCloseCircleFill v-else aria-label="Declined" class="size-[18px] shrink-0 text-danger" />
        <span class="grid min-w-0 flex-1">
          <strong class="truncate text-[12px]">{{ play.game_name }}</strong>
          <small class="truncate text-[11px] text-muted">
            {{ play.child_name || play.customer_name || play.card_uid }}
            <template v-if="play.status === 'refunded'"> · Refunded</template>
            <template v-else-if="play.status !== 'started'">
              · {{ REASONS[play.decline_reason ?? ""] ?? "Declined" }}
            </template>
          </small>
        </span>
        <span class="grid justify-items-end">
          <strong class="text-[12px]" :class="play.status === 'started' ? '' : 'text-muted line-through'">
            {{ inr(play.amount_minor) }}
          </strong>
          <small class="text-[10px] text-muted">{{ ago(play.created_at, now) }}</small>
        </span>
      </li>
    </TransitionGroup>
  </section>
</template>

<style>
.feed-enter-active {
  transition: all 0.4s ease;
}
.feed-enter-from {
  opacity: 0;
  transform: translateY(-6px);
  background: color-mix(in oklab, var(--color-primary) 12%, transparent);
}
</style>
