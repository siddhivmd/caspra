<script setup lang="ts">
import {
  RiCheckboxCircleLine,
  RiHistoryLine,
  RiPrinterLine,
  RiQrCodeLine,
  RiRefreshLine,
  RiUserAddLine,
  RiUserSearchLine,
} from "@remixicon/vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { arcadeApi, type GuestDetail, type RechargeOut } from "../../arcade/api";
import BandStatus from "../../arcade/BandStatus.vue";
import { dateTime, inr, METHOD_LABELS, phone } from "../../arcade/format";
import GuestPicker from "../../arcade/GuestPicker.vue";
import NewGuestModal from "../../arcade/NewGuestModal.vue";
import { printNow } from "../../arcade/print";
import RechargePanel from "../../arcade/RechargePanel.vue";
import ReceiptCard from "../../arcade/ReceiptCard.vue";
import UpiPayModal from "../../arcade/UpiPayModal.vue";
import WristbandCard from "../../arcade/WristbandCard.vue";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusMark from "../../components/StatusMark.vue";
import UiButton from "../../components/UiButton.vue";
import UiModal from "../../components/UiModal.vue";

const route = useRoute();
const router = useRouter();
const queryClient = useQueryClient();

const guestId = computed(() => (typeof route.query.guest === "string" ? route.query.guest : null));
const guest = useQuery({
  queryKey: ["arcade", "guest", guestId],
  queryFn: () => arcadeApi.guest(guestId.value as string),
  enabled: computed(() => guestId.value !== null),
});
const recent = useQuery({
  queryKey: ["arcade", "recharges", "recent"],
  queryFn: () => arcadeApi.recharges(undefined, 8),
});

const newGuestOpen = ref(false);
const wristbandOpen = ref(false);
const replaceOpen = ref(false);
const pendingUpi = ref<RechargeOut | null>(null);
const receipt = ref<RechargeOut | null>(null);

function select(id: string) {
  void router.replace({ query: { guest: id } });
}

async function refreshGuest() {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: ["arcade", "guest"] }),
    queryClient.invalidateQueries({ queryKey: ["arcade", "guests"] }),
    queryClient.invalidateQueries({ queryKey: ["arcade", "recharges"] }),
  ]);
}

function onGuestCreated(created: GuestDetail) {
  newGuestOpen.value = false;
  queryClient.setQueryData(["arcade", "guest", created.customer_id], created);
  select(created.customer_id);
  if (created.wristband) wristbandOpen.value = true;
}

async function onRechargeCreated(created: RechargeOut) {
  if (created.status === "pending") {
    pendingUpi.value = created;
    return;
  }
  receipt.value = created;
  await refreshGuest();
}

async function onUpiPaid(paid: RechargeOut) {
  pendingUpi.value = null;
  receipt.value = paid;
  await refreshGuest();
}

async function onUpiClosed() {
  pendingUpi.value = null;
  await refreshGuest();
}

const replaceBand = useMutation({
  mutationFn: (id: string) => arcadeApi.issueWristband(id, true),
  onSuccess: async (updated) => {
    replaceOpen.value = false;
    queryClient.setQueryData(["arcade", "guest", updated.customer_id], updated);
    await queryClient.invalidateQueries({ queryKey: ["arcade", "guests"] });
    wristbandOpen.value = true;
  },
});

function printBand(detail: GuestDetail) {
  if (!detail.wristband) return;
  void printNow({
    kind: "wristband",
    uid: detail.wristband.uid,
    guestName: detail.full_name,
    childName: detail.child_name,
  });
}
</script>

<template>
  <div>
    <PageHeader title="Counter" description="Register guests, issue QR wristbands and sell play credit." />

    <div class="grid items-start gap-4 lg:grid-cols-[minmax(320px,400px)_minmax(0,1fr)]">
      <div class="grid gap-4">
        <GuestPicker
          :selected-id="guestId"
          can-create
          @select="select"
          @create="newGuestOpen = true"
        />
        <section class="grid gap-2 rounded-xl border border-line bg-white p-4">
          <div class="flex items-center justify-between">
            <h3 class="text-[14px] font-bold">Recent recharges</h3>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-[11px] font-semibold text-primary"
              @click="recent.refetch()"
            >
              <RiRefreshLine aria-hidden="true" class="size-3.5" /> Refresh
            </button>
          </div>
          <DataState v-if="recent.isPending.value" message="Loading recharges" />
          <DataState
            v-else-if="recent.isError.value"
            kind="error"
            message="Recharges could not be loaded"
          />
          <DataState
            v-else-if="!recent.data.value?.items.length"
            kind="empty"
            message="No recharges yet today"
          />
          <ul v-else class="divide-y divide-line">
            <li v-for="item in recent.data.value.items" :key="item.id">
              <button
                type="button"
                class="flex w-full items-center gap-3 py-2 text-left hover:bg-subtle"
                :disabled="item.status !== 'paid'"
                @click="receipt = item"
              >
                <span class="grid min-w-0 flex-1">
                  <strong class="truncate text-[12px]">{{ item.customer_name }}</strong>
                  <small class="text-[11px] text-muted">
                    {{ item.receipt_no }} · {{ METHOD_LABELS[item.payment_method] }} ·
                    {{ dateTime(item.created_at) }}
                  </small>
                </span>
                <span class="grid justify-items-end">
                  <strong class="text-[12px]">{{ inr(item.paid_minor) }}</strong>
                  <StatusMark :value="item.status" />
                </span>
              </button>
            </li>
          </ul>
        </section>
      </div>

      <div class="grid gap-4">
        <section
          v-if="!guestId"
          class="grid min-h-[320px] place-items-center rounded-xl border border-dashed border-line-strong bg-white p-8 text-center"
        >
          <div class="grid max-w-[360px] justify-items-center gap-3">
            <RiUserSearchLine aria-hidden="true" class="size-10 text-primary" />
            <h3 class="text-[16px] font-bold">Who is at the counter?</h3>
            <p class="text-[12px] text-muted">
              Search by mobile number, name, child's name or wristband ID, or register a
              first-time visitor.
            </p>
            <UiButton :icon="RiUserAddLine" @click="newGuestOpen = true">Register new guest</UiButton>
          </div>
        </section>

        <DataState v-else-if="guest.isPending.value" message="Opening guest" />
        <DataState
          v-else-if="guest.isError.value"
          kind="error"
          message="This guest could not be loaded"
          retry
          @retry="guest.refetch()"
        />

        <template v-else-if="guest.data.value">
          <section class="grid gap-4 rounded-xl border border-line bg-white p-4 sm:grid-cols-[1fr_auto]">
            <div class="flex min-w-0 items-start gap-3">
              <span
                class="grid size-12 shrink-0 place-items-center rounded-full bg-primary/10 text-[18px] font-bold text-primary"
                aria-hidden="true"
              >
                {{ (guest.data.value.child_name || guest.data.value.full_name || "G").slice(0, 1) }}
              </span>
              <div class="grid min-w-0 gap-0.5">
                <h3 class="truncate text-[17px] font-bold">{{ guest.data.value.full_name }}</h3>
                <p class="truncate text-[12px] text-muted">
                  <span v-if="guest.data.value.child_name">Child: {{ guest.data.value.child_name }} · </span>
                  {{ phone(guest.data.value.phone) }}
                </p>
                <div class="mt-1 flex flex-wrap items-center gap-2">
                  <BandStatus :status="guest.data.value.wristband?.status ?? null" />
                  <span v-if="guest.data.value.wristband" class="font-mono text-[11px] text-muted">
                    {{ guest.data.value.wristband.uid }}
                  </span>
                </div>
              </div>
            </div>
            <div class="grid content-start justify-items-end gap-1 max-sm:justify-items-start">
              <span class="text-[11px] font-semibold uppercase tracking-wide text-muted">Balance</span>
              <strong
                class="text-[28px] leading-none"
                :class="guest.data.value.low_balance ? 'text-warning' : 'text-ink'"
              >
                {{ inr(guest.data.value.balance_minor) }}
              </strong>
              <span v-if="guest.data.value.low_balance" class="text-[11px] font-semibold text-warning">
                Low balance
              </span>
            </div>
            <div class="flex flex-wrap gap-2 sm:col-span-2">
              <UiButton
                v-if="guest.data.value.wristband?.status === 'active'"
                variant="secondary"
                :icon="RiQrCodeLine"
                @click="wristbandOpen = true"
              >
                Wristband QR
              </UiButton>
              <RouterLink
                :to="`/arcade/guests/${guest.data.value.customer_id}`"
                class="inline-flex min-h-9 items-center gap-2 rounded-md border border-line-strong bg-white px-3.5 text-[12px] font-semibold text-ink hover:bg-subtle"
              >
                <RiHistoryLine aria-hidden="true" class="size-4" /> History &amp; refunds
              </RouterLink>
              <UiButton variant="secondary" :icon="RiRefreshLine" @click="replaceOpen = true">
                {{ guest.data.value.wristband?.status === "active" ? "Replace lost band" : "Issue new band" }}
              </UiButton>
            </div>
          </section>

          <RechargePanel :guest="guest.data.value" @created="onRechargeCreated" />
        </template>
      </div>
    </div>

    <NewGuestModal :open="newGuestOpen" @close="newGuestOpen = false" @created="onGuestCreated" />

    <UiModal
      title="QR wristband"
      :open="wristbandOpen && !!guest.data.value?.wristband"
      width="lg"
      @close="wristbandOpen = false"
    >
      <div v-if="guest.data.value?.wristband" class="grid justify-items-center gap-4">
        <WristbandCard
          :uid="guest.data.value.wristband.uid"
          :guest-name="guest.data.value.full_name"
          :child-name="guest.data.value.child_name"
        />
        <p class="text-center text-[12px] text-muted">
          Fasten the band on the child's wrist. Game readers scan the QR code to start a play.
        </p>
      </div>
      <template #footer>
        <UiButton variant="secondary" @click="wristbandOpen = false">Done</UiButton>
        <UiButton
          :icon="RiPrinterLine"
          @click="guest.data.value && printBand(guest.data.value)"
        >
          Print wristband
        </UiButton>
      </template>
    </UiModal>

    <UiModal title="Replace wristband?" :open="replaceOpen" width="sm" @close="replaceOpen = false">
      <p class="text-[13px]">
        The current band will be marked <strong>lost</strong> and stop working at every game. The
        balance of {{ inr(guest.data.value?.balance_minor) }} moves to the new band automatically.
      </p>
      <template #footer>
        <UiButton variant="secondary" @click="replaceOpen = false">Keep current band</UiButton>
        <UiButton
          variant="danger"
          :disabled="replaceBand.isPending.value"
          @click="guestId && replaceBand.mutate(guestId)"
        >
          {{ replaceBand.isPending.value ? "Issuing..." : "Block and issue new band" }}
        </UiButton>
      </template>
    </UiModal>

    <UpiPayModal :recharge="pendingUpi" @paid="onUpiPaid" @close="onUpiClosed" />

    <UiModal title="Payment received" :open="receipt !== null" width="sm" @close="receipt = null">
      <div v-if="receipt" class="grid gap-4">
        <p class="flex items-center justify-center gap-2 text-[13px] font-semibold text-success">
          <RiCheckboxCircleLine aria-hidden="true" class="size-5" />
          {{ inr(receipt.total_credit_minor) }} added to the wristband
        </p>
        <ReceiptCard :recharge="receipt" />
      </div>
      <template #footer>
        <UiButton
          variant="secondary"
          :icon="RiPrinterLine"
          @click="receipt && printNow({ kind: 'receipt', recharge: receipt })"
        >
          Print receipt
        </UiButton>
        <UiButton @click="receipt = null">Done</UiButton>
      </template>
    </UiModal>
  </div>
</template>
