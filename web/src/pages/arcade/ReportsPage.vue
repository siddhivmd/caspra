<script setup lang="ts">
import { RiDownload2Line } from "@remixicon/vue";
import { keepPreviousData, useQuery } from "@tanstack/vue-query";
import { computed, reactive, ref } from "vue";

import { ApiError } from "../../api/client";
import { arcadeApi, downloadSalesCsv } from "../../arcade/api";
import { SERIES } from "../../arcade/charts";
import { CATEGORY_LABELS, count, inr, isoDate, METHOD_LABELS, shortDay } from "../../arcade/format";
import { brand } from "../../brand";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";
import UiButton from "../../components/UiButton.vue";

type Preset = "today" | "yesterday" | "7" | "30" | "month" | "custom";

function daysAgo(n: number) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return isoDate(d);
}
const today = isoDate(new Date());
const presets: { value: Preset; label: string }[] = [
  { value: "today", label: "Today" },
  { value: "yesterday", label: "Yesterday" },
  { value: "7", label: "Last 7 days" },
  { value: "30", label: "Last 30 days" },
  { value: "month", label: "This month" },
  { value: "custom", label: "Custom" },
];

const preset = ref<Preset>("7");
const custom = reactive({ from: daysAgo(6), to: today });
const range = computed(() => {
  switch (preset.value) {
    case "today":
      return { from: today, to: today };
    case "yesterday":
      return { from: daysAgo(1), to: daysAgo(1) };
    case "7":
      return { from: daysAgo(6), to: today };
    case "30":
      return { from: daysAgo(29), to: today };
    case "month":
      return { from: `${today.slice(0, 8)}01`, to: today };
    default:
      return { from: custom.from, to: custom.to };
  }
});
const rangeError = computed(() =>
  range.value.from > range.value.to ? "The start date must be on or before the end date" : "",
);

const report = useQuery({
  queryKey: ["arcade", "sales", range],
  queryFn: () => arcadeApi.sales(range.value.from, range.value.to),
  enabled: computed(() => !rangeError.value && Boolean(range.value.from && range.value.to)),
  placeholderData: keepPreviousData,
});
const r = computed(() => report.data.value);
const errorMessage = computed(() =>
  report.error.value instanceof ApiError ? report.error.value.message : "The report could not be loaded",
);

const totals = computed(() => {
  const v = r.value;
  if (!v) return null;
  const sum = (key: "cash_minor" | "card_minor" | "upi_minor" | "recharges") =>
    v.days.reduce((s, d) => s + d[key], 0);
  return { cash: sum("cash_minor"), card: sum("card_minor"), upi: sum("upi_minor"), recharges: sum("recharges") };
});
const tiles = computed(() => {
  const v = r.value;
  const t = totals.value;
  if (!v || !t) return [];
  return [
    { label: "Collected", value: inr(v.total_paid_minor), sub: `${count(t.recharges)} recharges` },
    { label: "Bonus credit given", value: inr(v.total_bonus_minor), sub: "Promotional, not revenue" },
    { label: "Played on games", value: inr(v.total_play_value_minor), sub: `${count(v.total_plays)} plays` },
    {
      label: "Average per play",
      value: inr(v.total_plays ? Math.round(v.total_play_value_minor / v.total_plays) : 0),
      sub: `${count(v.games.length)} games played`,
    },
  ];
});
const gameTotal = computed(() => r.value?.games.reduce((s, g) => s + g.value_minor, 0) ?? 0);
const methods = computed(() =>
  (["cash", "card", "upi"] as const).map((method, i) => {
    const row = r.value?.payment_methods.find((m) => m.method === method);
    const amount = row?.amount_minor ?? 0;
    const total = r.value?.total_paid_minor ?? 0;
    return { method, label: METHOD_LABELS[method], color: SERIES[i], amount, count: row?.count ?? 0, share: total ? amount / total : 0 };
  }),
);
const pct = (share: number) => `${(share * 100).toFixed(share > 0 && share < 0.1 ? 1 : 0)}%`;

const exporting = ref<"" | "daily" | "games">("");
const exportError = ref("");
async function exportCsv(kind: "daily" | "games") {
  exporting.value = kind;
  exportError.value = "";
  try {
    await downloadSalesCsv(kind, range.value.from, range.value.to);
  } catch {
    exportError.value = "The CSV could not be exported. Try again.";
  } finally {
    exporting.value = "";
  }
}
const periodLabel = computed(() =>
  range.value.from === range.value.to ? shortDay(range.value.from) : `${shortDay(range.value.from)} to ${shortDay(range.value.to)}`,
);
</script>

<template>
  <div>
    <PageHeader title="Sales reports" :description="`${brand.venueName} · ${periodLabel}. Amounts in ₹, venue time.`">
      <template #actions>
        <UiButton variant="secondary" :icon="RiDownload2Line" :disabled="!r || Boolean(rangeError) || exporting !== ''" @click="exportCsv('daily')">
          {{ exporting === "daily" ? "Exporting..." : "Daily CSV" }}
        </UiButton>
        <UiButton :icon="RiDownload2Line" :disabled="!r || Boolean(rangeError) || exporting !== ''" @click="exportCsv('games')">
          {{ exporting === "games" ? "Exporting..." : "Games CSV" }}
        </UiButton>
      </template>
    </PageHeader>

    <div class="mb-4 flex flex-wrap items-center gap-1.5" role="radiogroup" aria-label="Report period">
      <button
        v-for="option in presets"
        :key="option.value"
        type="button"
        role="radio"
        :aria-checked="preset === option.value"
        class="h-8 rounded-full border px-3.5 text-[12px] font-semibold"
        :class="preset === option.value ? 'border-primary bg-primary text-white' : 'border-line bg-white text-muted hover:text-ink'"
        @click="preset = option.value"
      >
        {{ option.label }}
      </button>
      <template v-if="preset === 'custom'">
        <label class="ml-2 flex items-center gap-1.5 text-[12px] text-muted">
          From <input v-model="custom.from" type="date" :max="today" class="h-8 rounded-lg border border-line bg-white px-2 text-ink" />
        </label>
        <label class="flex items-center gap-1.5 text-[12px] text-muted">
          To <input v-model="custom.to" type="date" :max="today" class="h-8 rounded-lg border border-line bg-white px-2 text-ink" />
        </label>
      </template>
    </div>
    <p v-if="rangeError || exportError" class="mb-3 text-[12px] text-danger" role="alert">{{ rangeError || exportError }}</p>

    <DataState v-if="rangeError" kind="empty" message="Pick a valid date range" />
    <DataState v-else-if="report.isPending.value" message="Building the report" />
    <DataState v-else-if="report.isError.value" kind="error" :message="errorMessage" retry @retry="report.refetch()" />
    <div v-else-if="r && totals" class="grid grid-cols-1 gap-4" :class="report.isFetching.value ? 'opacity-70' : ''">
      <section class="grid grid-cols-4 gap-3 max-[1100px]:grid-cols-2 max-[560px]:grid-cols-1">
        <article v-for="tile in tiles" :key="tile.label" class="rounded-xl border border-line bg-white p-4">
          <p class="text-[12px] font-semibold text-muted">{{ tile.label }}</p>
          <p class="mt-1 text-2xl font-bold tracking-tight">{{ tile.value }}</p>
          <p class="mt-1 text-[11px] text-muted">{{ tile.sub }}</p>
        </article>
      </section>

      <section class="rounded-xl border border-line bg-white p-4">
        <h2 class="mb-3 text-[14px] font-bold">Payment methods</h2>
        <div class="flex h-3 gap-0.5 overflow-hidden rounded-full bg-subtle" role="img" :aria-label="methods.map((m) => `${m.label} ${pct(m.share)}`).join(', ')">
          <div v-for="m in methods.filter((x) => x.share > 0)" :key="m.method" :style="{ width: pct(m.share), background: m.color }" :title="`${m.label}: ${inr(m.amount)}`" />
        </div>
        <ul class="mt-3 grid grid-cols-3 gap-3 text-[12px] max-[640px]:grid-cols-1">
          <li v-for="m in methods" :key="m.method" class="flex items-center gap-2 rounded-lg bg-subtle px-3 py-2">
            <span class="size-2.5 rounded-sm" :style="{ background: m.color }" />
            <span class="font-semibold">{{ m.label }}</span>
            <span class="text-muted">{{ count(m.count) }}</span>
            <span class="ml-auto font-semibold">{{ inr(m.amount) }}</span>
            <span class="w-11 text-right text-muted">{{ pct(m.share) }}</span>
          </li>
        </ul>
      </section>

      <section class="rounded-xl border border-line bg-white p-4">
        <h2 class="mb-3 text-[14px] font-bold">Daily sales</h2>
        <div class="overflow-x-auto">
          <table class="w-full min-w-[760px] text-right text-[12px] tabular-nums">
            <thead class="border-b border-line text-[11px] uppercase tracking-wide text-muted">
              <tr>
                <th class="py-2 pr-3 text-left font-semibold">Day</th>
                <th class="py-2 pr-3 font-semibold">Cash</th>
                <th class="py-2 pr-3 font-semibold">Card</th>
                <th class="py-2 pr-3 font-semibold">UPI</th>
                <th class="py-2 pr-3 font-semibold">Collected</th>
                <th class="py-2 pr-3 font-semibold">Bonus</th>
                <th class="py-2 pr-3 font-semibold">Recharges</th>
                <th class="py-2 pr-3 font-semibold">Plays</th>
                <th class="py-2 font-semibold">Played value</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="row in [...r.days].reverse()" :key="row.day" class="hover:bg-subtle">
                <td class="py-2 pr-3 text-left font-semibold whitespace-nowrap">{{ shortDay(row.day) }}</td>
                <td class="py-2 pr-3">{{ inr(row.cash_minor) }}</td>
                <td class="py-2 pr-3">{{ inr(row.card_minor) }}</td>
                <td class="py-2 pr-3">{{ inr(row.upi_minor) }}</td>
                <td class="py-2 pr-3 font-semibold">{{ inr(row.total_paid_minor) }}</td>
                <td class="py-2 pr-3 text-muted">{{ inr(row.bonus_minor) }}</td>
                <td class="py-2 pr-3">{{ count(row.recharges) }}</td>
                <td class="py-2 pr-3">{{ count(row.plays) }}</td>
                <td class="py-2">{{ inr(row.play_value_minor) }}</td>
              </tr>
            </tbody>
            <tfoot v-if="r.days.length > 1" class="border-t-2 border-line-strong font-bold">
              <tr>
                <td class="py-2 pr-3 text-left">Total</td>
                <td class="py-2 pr-3">{{ inr(totals.cash) }}</td>
                <td class="py-2 pr-3">{{ inr(totals.card) }}</td>
                <td class="py-2 pr-3">{{ inr(totals.upi) }}</td>
                <td class="py-2 pr-3">{{ inr(r.total_paid_minor) }}</td>
                <td class="py-2 pr-3">{{ inr(r.total_bonus_minor) }}</td>
                <td class="py-2 pr-3">{{ count(totals.recharges) }}</td>
                <td class="py-2 pr-3">{{ count(r.total_plays) }}</td>
                <td class="py-2">{{ inr(r.total_play_value_minor) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>

      <section class="rounded-xl border border-line bg-white p-4">
        <h2 class="mb-3 text-[14px] font-bold">Game-wise revenue</h2>
        <DataState v-if="!r.games.length" kind="empty" message="No plays in this period" />
        <div v-else class="overflow-x-auto">
          <table class="w-full min-w-[620px] text-[12px] tabular-nums">
            <thead class="border-b border-line text-[11px] uppercase tracking-wide text-muted">
              <tr>
                <th class="py-2 pr-3 text-left font-semibold">Game</th>
                <th class="py-2 pr-3 text-left font-semibold">Category</th>
                <th class="py-2 pr-3 text-right font-semibold">Plays</th>
                <th class="py-2 pr-3 text-right font-semibold">Revenue</th>
                <th class="w-[30%] py-2 text-left font-semibold">Share</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="game in r.games" :key="game.game_id" class="hover:bg-subtle">
                <td class="py-2 pr-3 font-semibold">{{ game.name }}</td>
                <td class="py-2 pr-3">{{ CATEGORY_LABELS[game.category] ?? game.category }}</td>
                <td class="py-2 pr-3 text-right">{{ count(game.plays) }}</td>
                <td class="py-2 pr-3 text-right font-semibold">{{ inr(game.value_minor) }}</td>
                <td class="py-2">
                  <span class="flex items-center gap-2">
                    <span class="h-1.5 flex-1 rounded-full bg-subtle">
                      <span class="block h-full rounded-full" :style="{ width: pct(gameTotal ? game.value_minor / gameTotal : 0), background: SERIES[0] }" />
                    </span>
                    <span class="w-11 text-right text-muted">{{ pct(gameTotal ? game.value_minor / gameTotal : 0) }}</span>
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</template>
