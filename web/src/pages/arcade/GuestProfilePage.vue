<script setup lang="ts">
import {
  RiArrowGoBackLine,
  RiArrowLeftLine,
  RiLockLine,
  RiLockUnlockLine,
  RiPrinterLine,
  RiWallet3Line,
} from "@remixicon/vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import { useRoute } from "vue-router";

import { ApiError } from "../../api/client";
import { arcadeApi, type PlayOut } from "../../arcade/api";
import BandStatus from "../../arcade/BandStatus.vue";
import { count, dateTime, inr, METHOD_LABELS, phone } from "../../arcade/format";
import { printNow } from "../../arcade/print";
import { PERM } from "../../arcade/roles";
import WristbandCard from "../../arcade/WristbandCard.vue";
import { useAuth } from "../../auth/useAuth";
import DataState from "../../components/DataState.vue";
import FormField from "../../components/FormField.vue";
import StatusMark from "../../components/StatusMark.vue";
import UiButton from "../../components/UiButton.vue";
import UiModal from "../../components/UiModal.vue";

const route = useRoute();
const queryClient = useQueryClient();
const { permissions } = useAuth();
const canSell = computed(() => permissions.value.has(PERM.pos));
const id = computed(() => String(route.params.id));

const guest = useQuery({ queryKey: ["arcade", "guest", id], queryFn: () => arcadeApi.guest(id.value) });
const recharges = useQuery({
  queryKey: ["arcade", "recharges", "guest", id],
  queryFn: () => arcadeApi.recharges(id.value, 50),
});
const plays = useQuery({
  queryKey: ["arcade", "plays", "guest", id],
  queryFn: () => arcadeApi.plays({ customer_id: id.value, limit: 50 }),
});
const tab = ref<"plays" | "recharges">("plays");

const error = ref("");
const fail = (caught: unknown) => {
  error.value = caught instanceof ApiError ? caught.message : "The change could not be saved";
};
async function refresh() {
  error.value = "";
  await queryClient.invalidateQueries({ queryKey: ["arcade"] });
}

const blockOpen = ref(false);
const toggleBlock = useMutation({
  mutationFn: (block: boolean) => (block ? arcadeApi.blockBand(id.value) : arcadeApi.unblockBand(id.value)),
  onSuccess: async () => {
    blockOpen.value = false;
    await refresh();
  },
  onError: fail,
});

const refundTarget = ref<PlayOut | null>(null);
const refundReason = ref("Machine did not start");
const refund = useMutation({
  mutationFn: (play: PlayOut) => arcadeApi.refundPlay(play.id, refundReason.value.trim()),
  onSuccess: async () => {
    refundTarget.value = null;
    await refresh();
  },
  onError: fail,
});

const bandStatus = computed(() => guest.data.value?.wristband?.status ?? null);
const tiles = computed(() => {
  const g = guest.data.value;
  if (!g) return [];
  return [
    { label: "Balance", value: inr(g.balance_minor), tone: g.low_balance ? "text-warning" : "" },
    { label: "Total paid", value: inr(g.total_recharged_minor), tone: "" },
    { label: "Bonus received", value: inr(g.total_bonus_minor), tone: "text-success" },
    { label: "Games played", value: `${count(g.plays_count)} · ${inr(g.total_played_minor)}`, tone: "" },
  ];
});

const REASONS: Record<string, string> = {
  insufficient_funds: "Low balance",
  card_blocked: "Band blocked",
  card_unknown: "Unknown band",
  game_disabled: "Game off",
  reader_offline: "Reader offline",
  duplicate_scan: "Double tap ignored",
  card_unassigned: "Band not linked",
};
</script>

<template>
  <div>
    <RouterLink to="/arcade/guests" class="mb-3 inline-flex items-center gap-1 text-[12px] font-semibold text-muted hover:text-ink">
      <RiArrowLeftLine aria-hidden="true" class="size-4" /> All guests
    </RouterLink>

    <DataState v-if="guest.isPending.value" message="Opening guest profile" />
    <DataState v-else-if="guest.isError.value" kind="error" message="This guest could not be found" />

    <div v-else-if="guest.data.value" class="grid gap-4">
      <section class="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-line bg-white p-5">
        <div class="flex min-w-0 items-start gap-4">
          <span class="grid size-14 shrink-0 place-items-center rounded-full bg-primary/10 text-[22px] font-bold text-primary" aria-hidden="true">
            {{ (guest.data.value.child_name || guest.data.value.full_name || "G").slice(0, 1) }}
          </span>
          <div class="grid gap-1">
            <h1 class="text-xl font-bold">{{ guest.data.value.full_name }}</h1>
            <p class="text-[12px] text-muted">
              <span v-if="guest.data.value.child_name">Child: {{ guest.data.value.child_name }} · </span>
              {{ phone(guest.data.value.phone) }}
              <span v-if="guest.data.value.email"> · {{ guest.data.value.email }}</span>
            </p>
            <p class="text-[11px] text-muted">
              Guest since {{ dateTime(guest.data.value.created_at) }} · Last played
              {{ dateTime(guest.data.value.last_visit_at) }}
            </p>
          </div>
        </div>
        <RouterLink
          v-if="canSell"
          :to="{ path: '/arcade/counter', query: { guest: guest.data.value.customer_id } }"
          class="inline-flex h-9 items-center gap-2 rounded-md bg-primary px-3.5 text-[12px] font-semibold text-white hover:bg-primary-hover"
        >
          <RiWallet3Line aria-hidden="true" class="size-4" /> Recharge
        </RouterLink>
      </section>

      <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div v-for="tile in tiles" :key="tile.label" class="rounded-xl border border-line bg-white p-4">
          <p class="text-[11px] font-semibold uppercase tracking-wide text-muted">{{ tile.label }}</p>
          <p class="mt-1 text-[20px] font-bold" :class="tile.tone">{{ tile.value }}</p>
        </div>
      </div>

      <div class="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section class="grid min-w-0 gap-3 rounded-xl border border-line bg-white p-4">
          <div class="grid w-fit grid-cols-2 gap-1 rounded-lg bg-subtle p-1" role="tablist">
            <button
              v-for="option in (['plays', 'recharges'] as const)"
              :key="option"
              type="button"
              role="tab"
              :aria-selected="tab === option"
              class="h-8 rounded-md px-4 text-[12px] font-semibold capitalize"
              :class="tab === option ? 'bg-white shadow-sm' : 'text-muted'"
              @click="tab = option"
            >
              {{ option === "plays" ? "Play history" : "Recharge history" }}
            </button>
          </div>

          <template v-if="tab === 'plays'">
            <DataState v-if="plays.isPending.value" message="Loading plays" />
            <DataState v-else-if="!plays.data.value?.items.length" kind="empty" message="No games played yet" />
            <ul v-else class="divide-y divide-line">
              <li v-for="play in plays.data.value.items" :key="play.id" class="flex items-center gap-3 py-2.5">
                <span class="grid min-w-0 flex-1">
                  <strong class="truncate text-[12px]">{{ play.game_name }}</strong>
                  <small class="text-[11px] text-muted">
                    {{ dateTime(play.created_at) }} · {{ play.card_uid }}
                    <template v-if="play.decline_reason"> · {{ REASONS[play.decline_reason] }}</template>
                  </small>
                </span>
                <span
                  class="rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize"
                  :class="{
                    'bg-success-soft text-success': play.status === 'started',
                    'bg-danger-soft text-danger': play.status === 'declined',
                    'bg-warning-soft text-warning': play.status === 'refunded',
                  }"
                >
                  {{ play.status }}
                </span>
                <strong class="w-16 text-right text-[12px]" :class="play.status !== 'started' ? 'text-muted line-through' : ''">
                  {{ inr(play.amount_minor) }}
                </strong>
                <button
                  v-if="canSell && play.status === 'started'"
                  type="button"
                  class="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold text-primary hover:bg-primary/5"
                  @click="refundTarget = play"
                >
                  <RiArrowGoBackLine aria-hidden="true" class="size-3.5" /> Refund
                </button>
                <span v-else-if="canSell" class="w-[62px]" />
              </li>
            </ul>
          </template>

          <template v-else>
            <DataState v-if="recharges.isPending.value" message="Loading recharges" />
            <DataState v-else-if="!recharges.data.value?.items.length" kind="empty" message="No recharges yet" />
            <ul v-else class="divide-y divide-line">
              <li v-for="item in recharges.data.value.items" :key="item.id" class="flex items-center gap-3 py-2.5">
                <span class="grid min-w-0 flex-1">
                  <strong class="truncate text-[12px]">{{ item.pack_name ? `${item.pack_name} pack` : "Custom recharge" }}</strong>
                  <small class="text-[11px] text-muted">
                    {{ item.receipt_no }} · {{ METHOD_LABELS[item.payment_method] }} · {{ dateTime(item.created_at) }}
                  </small>
                </span>
                <StatusMark :value="item.status" />
                <span class="grid w-24 justify-items-end">
                  <strong class="text-[12px]">{{ inr(item.paid_minor) }}</strong>
                  <small v-if="item.bonus_minor" class="text-[10px] font-semibold text-success">+{{ inr(item.bonus_minor) }} bonus</small>
                </span>
                <button
                  v-if="item.status === 'paid'"
                  type="button"
                  class="rounded-md p-1.5 text-muted hover:bg-subtle hover:text-ink"
                  aria-label="Print receipt"
                  title="Print receipt"
                  @click="printNow({ kind: 'receipt', recharge: item })"
                >
                  <RiPrinterLine aria-hidden="true" class="size-4" />
                </button>
                <span v-else class="w-7" />
              </li>
            </ul>
          </template>
        </section>

        <section class="grid min-w-0 gap-3 rounded-xl border border-line bg-white p-4">
          <div class="flex items-center justify-between">
            <h3 class="text-[14px] font-bold">Wristband</h3>
            <BandStatus :status="bandStatus" />
          </div>
          <template v-if="guest.data.value.wristband">
            <div class="min-w-0">
              <WristbandCard
                :uid="guest.data.value.wristband.uid"
                :guest-name="guest.data.value.full_name"
                :child-name="guest.data.value.child_name"
              />
            </div>
            <div v-if="canSell" class="flex flex-wrap gap-2">
              <UiButton
                v-if="bandStatus === 'active'"
                variant="secondary"
                :icon="RiLockLine"
                @click="blockOpen = true"
              >
                Block band
              </UiButton>
              <UiButton
                v-else-if="bandStatus === 'blocked'"
                :icon="RiLockUnlockLine"
                :disabled="toggleBlock.isPending.value"
                @click="toggleBlock.mutate(false)"
              >
                Unblock band
              </UiButton>
              <UiButton
                v-if="bandStatus === 'active'"
                variant="secondary"
                :icon="RiPrinterLine"
                @click="printNow({ kind: 'wristband', uid: guest.data.value.wristband.uid, guestName: guest.data.value.full_name, childName: guest.data.value.child_name })"
              >
                Reprint
              </UiButton>
            </div>
          </template>
          <DataState v-else kind="empty" message="No wristband issued yet" />
          <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>

          <div v-if="guest.data.value.wristbands.length > 1" class="grid gap-1 border-t border-line pt-3">
            <p class="text-[11px] font-semibold uppercase tracking-wide text-muted">Band history</p>
            <div v-for="band in guest.data.value.wristbands" :key="band.card_id" class="flex items-center justify-between text-[12px]">
              <span class="font-mono">{{ band.uid }}</span>
              <span class="flex items-center gap-2 text-muted">
                {{ dateTime(band.issued_at) }}
                <BandStatus :status="band.status" />
              </span>
            </div>
          </div>
        </section>
      </div>
    </div>

    <UiModal title="Block this wristband?" :open="blockOpen" width="sm" @close="blockOpen = false">
      <p class="text-[13px]">
        Every game will refuse this band until it is unblocked. Use this when a band is reported
        lost or stolen. The balance stays safe on the guest's account.
      </p>
      <template #footer>
        <UiButton variant="secondary" @click="blockOpen = false">Cancel</UiButton>
        <UiButton variant="danger" :disabled="toggleBlock.isPending.value" @click="toggleBlock.mutate(true)">
          Block band
        </UiButton>
      </template>
    </UiModal>

    <UiModal title="Refund this play?" :open="refundTarget !== null" width="sm" @close="refundTarget = null">
      <div v-if="refundTarget" class="grid gap-3">
        <p class="text-[13px]">
          {{ inr(refundTarget.amount_minor) }} for <strong>{{ refundTarget.game_name }}</strong> goes back
          to the guest's balance. It is posted as a ledger refund and removed from game revenue.
        </p>
        <FormField label="Reason">
          <input v-model="refundReason" required minlength="3" maxlength="200" />
        </FormField>
      </div>
      <template #footer>
        <UiButton variant="secondary" @click="refundTarget = null">Cancel</UiButton>
        <UiButton
          :disabled="refund.isPending.value || refundReason.trim().length < 3"
          @click="refundTarget && refund.mutate(refundTarget)"
        >
          {{ refund.isPending.value ? "Refunding..." : "Refund to balance" }}
        </UiButton>
      </template>
    </UiModal>
  </div>
</template>
