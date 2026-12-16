<script setup lang="ts">
import {
  RiCameraLine,
  RiCheckboxCircleFill,
  RiCloseCircleFill,
  RiListCheck2,
  RiLoader4Line,
  RiQrScan2Line,
} from "@remixicon/vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { computed, ref, watch } from "vue";

import { ApiError } from "../api/client";
import UiButton from "../components/UiButton.vue";
import UiModal from "../components/UiModal.vue";
import { arcadeApi, type GameOut, type PlayResult, type RechargeOut } from "./api";
import BandPicker from "./BandPicker.vue";
import CameraScanner from "./CameraScanner.vue";
import { inr } from "./format";
import GameArt from "./GameArt.vue";
import { beep } from "./sound";
import UpiPayModal from "./UpiPayModal.vue";

const props = defineProps<{ game: GameOut | null }>();
const emit = defineEmits<{ close: [] }>();
const queryClient = useQueryClient();

const cameraUsable = typeof navigator !== "undefined" && !!navigator.mediaDevices && window.isSecureContext;
const mode = ref<"camera" | "list">(cameraUsable ? "camera" : "list");
const result = ref<PlayResult | null>(null);
const lastUid = ref("");
const error = ref("");
const topup = ref<RechargeOut | null>(null);

const packs = useQuery({
  queryKey: ["arcade", "packs"],
  queryFn: () => arcadeApi.packs(),
  enabled: computed(() => result.value?.decline_reason === "insufficient_funds"),
});
const topupPacks = computed(() => (packs.data.value ?? []).slice(0, 3));

watch(
  () => props.game?.id,
  () => reset(),
);

function reset() {
  result.value = null;
  error.value = "";
  topup.value = null;
}

const play = useMutation({
  mutationFn: (uid: string) => arcadeApi.play(props.game?.id as string, uid),
  onSuccess: async (played) => {
    result.value = played;
    beep(played.status === "started" ? "ok" : "fail");
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["arcade", "plays"] }),
      queryClient.invalidateQueries({ queryKey: ["arcade", "games"] }),
    ]);
  },
  onError: (caught) => {
    beep("fail");
    error.value = caught instanceof ApiError ? caught.message : "The reader could not be reached";
  },
});

function scan(uid: string) {
  if (!props.game || play.isPending.value) return;
  reset();
  lastUid.value = uid.toUpperCase();
  play.mutate(lastUid.value);
}

const startTopup = useMutation({
  mutationFn: (packId: string) => arcadeApi.readerTopup(lastUid.value, packId),
  onSuccess: (created) => (topup.value = created),
  onError: (caught) => {
    error.value = caught instanceof ApiError ? caught.message : "The top-up could not be started";
  },
});

function onTopupPaid() {
  topup.value = null;
  // Paid at the machine: retry the same band straight away.
  scan(lastUid.value);
}

const guestLabel = computed(() => result.value?.child_name || result.value?.customer_name || lastUid.value);
</script>

<template>
  <UiModal :title="game ? game.name : 'Scan wristband'" :open="game !== null" width="md" @close="emit('close')">
    <div v-if="game" class="grid gap-4">
      <div class="flex items-center gap-3 rounded-lg bg-subtle p-2.5">
        <div class="size-12 shrink-0 overflow-hidden rounded-md">
          <GameArt :category="game.category" :image-url="game.image_url" :name="game.name" />
        </div>
        <div class="grid min-w-0 flex-1">
          <strong class="truncate text-[13px]">{{ game.reader_name ?? "Game reader" }}</strong>
          <small class="text-[11px] text-muted">Signed Device API call · server-side mock reader</small>
        </div>
        <strong class="text-[18px]">{{ inr(game.price_minor) }}</strong>
      </div>

      <!-- Result -->
      <div
        v-if="play.isPending.value"
        class="grid min-h-[220px] place-items-center rounded-xl border border-line"
        role="status"
      >
        <span class="grid justify-items-center gap-2 text-[13px] font-semibold text-muted">
          <RiLoader4Line aria-hidden="true" class="size-8 animate-spin text-primary" />
          Reading wristband...
        </span>
      </div>

      <div
        v-else-if="result && result.status === 'started'"
        class="grid min-h-[220px] place-items-center rounded-xl bg-success-soft p-6 text-center"
        role="status"
      >
        <div class="grid justify-items-center gap-1.5">
          <RiCheckboxCircleFill aria-hidden="true" class="size-14 animate-[pop_300ms_ease-out] text-success" />
          <strong class="text-[22px] text-success">Game started!</strong>
          <span class="text-[13px] text-ink">{{ guestLabel }} · {{ inr(result.amount_minor) }} charged</span>
          <span class="mt-2 rounded-full bg-white px-4 py-1.5 text-[15px] font-bold text-ink shadow-sm">
            Balance {{ inr(result.balance_after_minor) }}
          </span>
        </div>
      </div>

      <div
        v-else-if="result"
        class="grid min-h-[220px] place-items-center rounded-xl bg-danger-soft p-6 text-center"
        role="alert"
      >
        <div class="grid w-full justify-items-center gap-1.5">
          <RiCloseCircleFill aria-hidden="true" class="size-14 animate-[pop_300ms_ease-out] text-danger" />
          <strong class="text-[20px] text-danger">{{ result.message }}</strong>
          <span class="text-[13px]">
            {{ guestLabel }}
            <template v-if="result.balance_after_minor !== null">
              · Balance {{ inr(result.balance_after_minor) }}
            </template>
          </span>
          <div
            v-if="result.decline_reason === 'insufficient_funds'"
            class="mt-3 grid w-full gap-2 rounded-lg bg-white p-3"
          >
            <span class="text-[12px] font-semibold">Top up right here with UPI</span>
            <div class="grid grid-cols-3 gap-2">
              <button
                v-for="pack in topupPacks"
                :key="pack.id"
                type="button"
                class="grid rounded-lg border-2 border-line px-2 py-2 hover:border-primary disabled:opacity-50"
                :disabled="startTopup.isPending.value"
                @click="startTopup.mutate(pack.id)"
              >
                <strong class="text-[15px]">{{ inr(pack.price_minor) }}</strong>
                <small v-if="pack.bonus_minor" class="text-[10px] font-semibold text-success">
                  +{{ inr(pack.bonus_minor) }} bonus
                </small>
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Scanner -->
      <div v-else class="grid gap-3">
        <div class="grid grid-cols-2 gap-1 rounded-lg bg-subtle p-1" role="tablist">
          <button
            type="button"
            role="tab"
            :aria-selected="mode === 'camera'"
            class="flex h-9 items-center justify-center gap-2 rounded-md text-[12px] font-semibold"
            :class="mode === 'camera' ? 'bg-white text-ink shadow-sm' : 'text-muted'"
            @click="mode = 'camera'"
          >
            <RiCameraLine aria-hidden="true" class="size-4" /> Camera
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="mode === 'list'"
            class="flex h-9 items-center justify-center gap-2 rounded-md text-[12px] font-semibold"
            :class="mode === 'list' ? 'bg-white text-ink shadow-sm' : 'text-muted'"
            @click="mode = 'list'"
          >
            <RiListCheck2 aria-hidden="true" class="size-4" /> Pick wristband
          </button>
        </div>
        <CameraScanner v-if="mode === 'camera'" @scanned="scan" />
        <BandPicker v-else @picked="scan" />
      </div>

      <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
    </div>

    <template v-if="result || error" #footer>
      <UiButton variant="secondary" @click="emit('close')">Close</UiButton>
      <UiButton :icon="RiQrScan2Line" @click="reset">Scan next wristband</UiButton>
    </template>
  </UiModal>

  <UpiPayModal
    :recharge="topup"
    via="reader"
    title="Pay at the game with UPI"
    @paid="onTopupPaid"
    @close="topup = null"
  />
</template>

<style>
@keyframes pop {
  0% {
    transform: scale(0.4);
    opacity: 0;
  }
  70% {
    transform: scale(1.12);
  }
}
</style>
