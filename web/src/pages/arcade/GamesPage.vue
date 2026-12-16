<script setup lang="ts">
import { RiAddLine, RiEditLine, RiWifiLine, RiWifiOffLine } from "@remixicon/vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { computed, ref } from "vue";

import { ApiError } from "../../api/client";
import { arcadeApi, type GameOut, type PackOut } from "../../arcade/api";
import { CATEGORY_LABELS, count, inr } from "../../arcade/format";
import GameArt from "../../arcade/GameArt.vue";
import GameFormModal from "../../arcade/GameFormModal.vue";
import PackFormModal from "../../arcade/PackFormModal.vue";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";
import UiButton from "../../components/UiButton.vue";

const queryClient = useQueryClient();
const tab = ref<"games" | "packs">("games");
const notice = ref("");

const games = useQuery({ queryKey: ["arcade", "games"], queryFn: arcadeApi.games });
const packs = useQuery({ queryKey: ["arcade", "packs", "all"], queryFn: () => arcadeApi.packs(false) });

const openGames = computed(() => games.data.value?.filter((g) => g.enabled).length ?? 0);
const offlineReaders = computed(
  () => games.data.value?.filter((g) => g.device_id && g.reader_status !== "active").length ?? 0,
);

const gameModal = ref(false);
const editingGame = ref<GameOut | null>(null);
function editGame(game: GameOut | null) {
  editingGame.value = game;
  gameModal.value = true;
}
const packModal = ref(false);
const editingPack = ref<PackOut | null>(null);
function editPack(pack: PackOut | null) {
  editingPack.value = pack;
  packModal.value = true;
}

function failed(caught: unknown) {
  notice.value = caught instanceof ApiError ? caught.message : "That change could not be saved";
}
const refreshGames = () => queryClient.invalidateQueries({ queryKey: ["arcade", "games"] });

const toggleGame = useMutation({
  mutationFn: (game: GameOut) => arcadeApi.updateGame(game.id, { enabled: !game.enabled }),
  onSuccess: refreshGames,
  onError: failed,
});
const toggleReader = useMutation({
  mutationFn: (game: GameOut) =>
    arcadeApi.setReaderStatus(game.device_id ?? "", game.reader_status === "active" ? "inactive" : "active"),
  onSuccess: refreshGames,
  onError: failed,
});
const togglePack = useMutation({
  mutationFn: (pack: PackOut) => arcadeApi.updatePack(pack.id, { active: !pack.active }),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ["arcade", "packs"] }),
  onError: failed,
});
</script>

<template>
  <div>
    <PageHeader title="Games & pricing" description="What's on the floor, what a play costs, and the packs sold at the counter.">
      <template #actions>
        <UiButton v-if="tab === 'games'" :icon="RiAddLine" @click="editGame(null)">Add game</UiButton>
        <UiButton v-else :icon="RiAddLine" @click="editPack(null)">New pack</UiButton>
      </template>
    </PageHeader>

    <div class="mb-4 flex flex-wrap items-center gap-1.5" role="tablist">
      <button
        v-for="option in [
          { value: 'games', label: 'Games' },
          { value: 'packs', label: 'Recharge packs' },
        ] as const"
        :key="option.value"
        type="button"
        role="tab"
        :aria-selected="tab === option.value"
        class="h-8 rounded-full border px-3.5 text-[12px] font-semibold"
        :class="tab === option.value ? 'border-primary bg-primary text-white' : 'border-line bg-white text-muted hover:text-ink'"
        @click="tab = option.value"
      >
        {{ option.label }}
      </button>
      <span v-if="tab === 'games' && games.data.value" class="ml-auto text-[12px] text-muted">
        {{ openGames }} of {{ games.data.value.length }} open
        <template v-if="offlineReaders"> · <span class="font-semibold text-warning">{{ offlineReaders }} reader offline</span></template>
      </span>
    </div>

    <p v-if="notice" class="mb-3 rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-[12px] text-danger" role="alert">
      {{ notice }}
      <button type="button" class="ml-2 font-semibold underline" @click="notice = ''">Dismiss</button>
    </p>

    <section v-if="tab === 'games'" class="rounded-xl border border-line bg-white p-4">
      <DataState v-if="games.isPending.value" message="Loading games" />
      <DataState v-else-if="games.isError.value" kind="error" message="Games could not be loaded" retry @retry="games.refetch()" />
      <DataState v-else-if="!games.data.value?.length" kind="empty" message="No games yet. Add the first machine on your floor." />
      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[760px] text-left text-[12px]">
          <thead class="border-b border-line text-[11px] uppercase tracking-wide text-muted">
            <tr>
              <th class="py-2 pr-3 font-semibold">Game</th>
              <th class="py-2 pr-3 font-semibold">Category</th>
              <th class="py-2 pr-3 text-right font-semibold">Per play</th>
              <th class="py-2 pr-3 text-right font-semibold">Plays today</th>
              <th class="py-2 pr-3 font-semibold">Reader (simulated)</th>
              <th class="py-2 pr-3 font-semibold">Status</th>
              <th class="py-2" />
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            <tr v-for="game in games.data.value" :key="game.id" :class="game.enabled ? '' : 'opacity-60'">
              <td class="py-2 pr-3">
                <span class="flex items-center gap-2.5">
                  <span class="size-9 shrink-0 overflow-hidden rounded-md">
                    <GameArt :category="game.category" :image-url="game.image_url" :name="game.name" />
                  </span>
                  <span>
                    <span class="block font-semibold">{{ game.name }}</span>
                    <span v-if="game.description" class="block max-w-[260px] truncate text-[11px] text-muted">{{ game.description }}</span>
                  </span>
                </span>
              </td>
              <td class="py-2 pr-3">{{ CATEGORY_LABELS[game.category] }}</td>
              <td class="py-2 pr-3 text-right font-semibold">{{ inr(game.price_minor) }}</td>
              <td class="py-2 pr-3 text-right">{{ count(game.plays_today) }}</td>
              <td class="py-2 pr-3">
                <button
                  v-if="game.device_id"
                  type="button"
                  class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold"
                  :class="game.reader_status === 'active' ? 'border-success/30 text-success' : 'border-warning/40 text-warning'"
                  :title="game.reader_status === 'active' ? 'Take this reader offline' : 'Bring this reader back online'"
                  :disabled="toggleReader.isPending.value"
                  @click="toggleReader.mutate(game)"
                >
                  <component :is="game.reader_status === 'active' ? RiWifiLine : RiWifiOffLine" class="size-3.5" />
                  {{ game.reader_status === "active" ? "Online" : "Offline" }}
                </button>
                <span v-else class="text-muted">No reader</span>
                <span v-if="game.reader_name" class="ml-2 font-mono text-[10px] text-muted">{{ game.reader_name }}</span>
              </td>
              <td class="py-2 pr-3">
                <label class="inline-flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    class="size-4 accent-primary"
                    :checked="game.enabled"
                    :disabled="toggleGame.isPending.value"
                    @change="toggleGame.mutate(game)"
                  />
                  {{ game.enabled ? "Open" : "Closed" }}
                </label>
              </td>
              <td class="py-2 text-right">
                <UiButton variant="ghost" :icon="RiEditLine" @click="editGame(game)">Edit</UiButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-else class="rounded-xl border border-line bg-white p-4">
      <DataState v-if="packs.isPending.value" message="Loading packs" />
      <DataState v-else-if="packs.isError.value" kind="error" message="Packs could not be loaded" retry @retry="packs.refetch()" />
      <DataState v-else-if="!packs.data.value?.length" kind="empty" message="No recharge packs yet" />
      <div v-else class="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-3">
        <article
          v-for="pack in packs.data.value"
          :key="pack.id"
          class="grid gap-2 rounded-xl border p-4"
          :class="[pack.highlight ? 'border-primary' : 'border-line', pack.active ? '' : 'opacity-60']"
        >
          <div class="flex items-center justify-between gap-2">
            <h2 class="font-bold">{{ pack.name }}</h2>
            <span v-if="pack.highlight" class="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-bold text-primary">Popular</span>
          </div>
          <p class="text-2xl font-bold tracking-tight">{{ inr(pack.price_minor) }}</p>
          <p class="text-[12px] text-muted">
            <template v-if="pack.bonus_minor">+ {{ inr(pack.bonus_minor) }} bonus · {{ inr(pack.price_minor + pack.bonus_minor) }} credit</template>
            <template v-else>No bonus</template>
          </p>
          <div class="mt-1 flex items-center justify-between">
            <label class="inline-flex cursor-pointer items-center gap-2 text-[12px]">
              <input type="checkbox" class="size-4 accent-primary" :checked="pack.active" @change="togglePack.mutate(pack)" />
              {{ pack.active ? "On sale" : "Hidden" }}
            </label>
            <UiButton variant="ghost" :icon="RiEditLine" @click="editPack(pack)">Edit</UiButton>
          </div>
        </article>
      </div>
    </section>

    <GameFormModal :open="gameModal" :game="editingGame" @close="gameModal = false" />
    <PackFormModal :open="packModal" :pack="editingPack" @close="packModal = false" />
  </div>
</template>
