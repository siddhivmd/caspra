<script setup lang="ts">
import { RiQrScan2Line, RiToolsLine } from "@remixicon/vue";
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";

import ActivityFeed from "../../arcade/ActivityFeed.vue";
import { arcadeApi, type GameOut } from "../../arcade/api";
import { CATEGORY_LABELS, count, inr } from "../../arcade/format";
import GameArt from "../../arcade/GameArt.vue";
import ScanModal from "../../arcade/ScanModal.vue";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";

const games = useQuery({
  queryKey: ["arcade", "games"],
  queryFn: () => arcadeApi.games(),
  refetchInterval: 15_000,
});
const category = ref<string>("all");
const active = ref<GameOut | null>(null);

const categories = computed(() => {
  const present = new Set<string>((games.data.value ?? []).map((game) => game.category));
  return ["all", ...Object.keys(CATEGORY_LABELS).filter((key) => present.has(key))];
});
const visible = computed(() =>
  (games.data.value ?? []).filter(
    (game) => category.value === "all" || game.category === category.value,
  ),
);
const playsToday = computed(() =>
  (games.data.value ?? []).reduce((total, game) => total + game.plays_today, 0),
);

function readiness(game: GameOut) {
  if (!game.enabled) return { label: "Switched off", tone: "bg-subtle text-muted" };
  if (game.reader_status !== "active") return { label: "Reader offline", tone: "bg-danger-soft text-danger" };
  return { label: "Ready", tone: "bg-success-soft text-success" };
}

function open(game: GameOut) {
  if (game.enabled) active.value = game;
}
</script>

<template>
  <div>
    <PageHeader
      title="Game floor"
      description="Tap a game, then scan a wristband to start a play. Readers are simulated."
    >
      <template #actions>
        <div class="flex items-center gap-2 rounded-md border border-line bg-white px-3 py-2 text-[12px]">
          <RiQrScan2Line aria-hidden="true" class="size-4 text-primary" />
          <strong>{{ count(playsToday) }}</strong> plays today
        </div>
      </template>
    </PageHeader>

    <div class="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div class="grid gap-3">
        <div class="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Filter by category">
          <button
            v-for="key in categories"
            :key="key"
            type="button"
            role="radio"
            :aria-checked="category === key"
            class="h-8 rounded-full border px-3.5 text-[12px] font-semibold transition-colors"
            :class="category === key ? 'border-primary bg-primary text-white' : 'border-line bg-white text-muted hover:text-ink'"
            @click="category = key"
          >
            {{ key === "all" ? "All games" : CATEGORY_LABELS[key] }}
          </button>
        </div>

        <DataState v-if="games.isPending.value" message="Loading the game floor" />
        <DataState
          v-else-if="games.isError.value"
          kind="error"
          message="Games could not be loaded"
          retry
          @retry="games.refetch()"
        />
        <DataState
          v-else-if="!visible.length"
          kind="empty"
          message="No games yet. An owner can add them under Games."
        />
        <div v-else class="grid grid-cols-[repeat(auto-fill,minmax(190px,1fr))] gap-3">
          <button
            v-for="game in visible"
            :key="game.id"
            type="button"
            class="group grid overflow-hidden rounded-xl border border-line bg-white text-left transition hover:-translate-y-0.5 hover:border-primary hover:shadow-panel disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0 disabled:hover:border-line disabled:hover:shadow-none"
            :disabled="!game.enabled"
            :aria-label="`${game.name}, ${inr(game.price_minor)} per play`"
            @click="open(game)"
          >
            <div class="relative h-28">
              <GameArt :category="game.category" :image-url="game.image_url" :name="game.name" />
              <span
                class="absolute left-2 top-2 rounded-full px-2 py-0.5 text-[10px] font-bold"
                :class="readiness(game).tone"
              >
                {{ readiness(game).label }}
              </span>
              <span
                v-if="!game.enabled"
                class="absolute inset-0 grid place-items-center bg-white/50"
                aria-hidden="true"
              >
                <RiToolsLine class="size-8 text-ink/60" />
              </span>
            </div>
            <div class="grid gap-1 p-3">
              <strong class="truncate text-[13px]">{{ game.name }}</strong>
              <div class="flex items-center justify-between text-[11px] text-muted">
                <span>{{ CATEGORY_LABELS[game.category] ?? game.category }}</span>
                <span>{{ count(game.plays_today) }} today</span>
              </div>
              <div class="mt-1 flex items-center justify-between">
                <strong class="text-[16px]">{{ inr(game.price_minor) }}</strong>
                <span
                  v-if="game.enabled"
                  class="inline-flex items-center gap-1 text-[11px] font-semibold text-primary opacity-0 transition-opacity group-hover:opacity-100"
                >
                  <RiQrScan2Line aria-hidden="true" class="size-3.5" /> Scan
                </span>
              </div>
            </div>
          </button>
        </div>
      </div>

      <div class="xl:sticky xl:top-[82px]">
        <ActivityFeed :limit="15" />
      </div>
    </div>

    <ScanModal :game="active" @close="active = null" />
  </div>
</template>
