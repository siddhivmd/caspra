<script setup lang="ts">
import { RiAlertLine, RiFileChartLine, RiProhibitedLine } from "@remixicon/vue";
import { keepPreviousData, useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";

import { arcadeApi } from "../../arcade/api";
import { SERIES } from "../../arcade/charts";
import { CATEGORY_LABELS, count, inr, METHOD_LABELS } from "../../arcade/format";
import HoursChart from "../../arcade/HoursChart.vue";
import TrendChart from "../../arcade/TrendChart.vue";
import { brand } from "../../brand";
import DataState from "../../components/DataState.vue";
import PageHeader from "../../components/PageHeader.vue";
import UiButton from "../../components/UiButton.vue";

const days = ref<7 | 30>(7);
const dash = useQuery({
  queryKey: ["arcade", "dashboard", days],
  queryFn: () => arcadeApi.dashboard(days.value),
  placeholderData: keepPreviousData,
  refetchInterval: 30_000,
});
const d = computed(() => dash.data.value);

const kpis = computed(() => {
  const v = d.value;
  if (!v) return [];
  const t = v.today;
  const y = v.yesterday;
  return [
    { label: "Recharge revenue", value: inr(t.recharge_revenue_minor), sub: `${count(t.recharge_count)} recharges · yesterday ${inr(y.recharge_revenue_minor)}` },
    { label: "Played on games", value: inr(t.play_value_minor), sub: `${count(t.plays_count)} plays · yesterday ${inr(y.play_value_minor)}` },
    { label: "Active wristbands", value: count(t.active_wristbands), sub: `${count(t.new_guests)} new guests today` },
    { label: "Unspent balance", value: inr(v.outstanding_balance_minor), sub: "Credit held on all wristbands" },
  ];
});

const maxGame = computed(() => Math.max(1, ...(d.value?.top_games.map((g) => g.value_minor) ?? [])));
const methodTotal = computed(() => d.value?.payment_methods.reduce((s, m) => s + m.amount_minor, 0) ?? 0);
const methods = computed(() =>
  (["cash", "card", "upi"] as const).map((method, i) => {
    const row = d.value?.payment_methods.find((m) => m.method === method);
    const amount = row?.amount_minor ?? 0;
    return {
      method,
      label: METHOD_LABELS[method],
      color: SERIES[i],
      amount,
      count: row?.count ?? 0,
      share: methodTotal.value ? amount / methodTotal.value : 0,
    };
  }),
);
const pct = (share: number) => `${Math.round(share * 100)}%`;
</script>

<template>
  <div>
    <PageHeader title="Today at a glance" :description="`${brand.venueName} today, updated every 30 seconds.`">
      <template #actions>
        <div class="flex rounded-full border border-line bg-white p-0.5" role="radiogroup" aria-label="Trend period">
          <button
            v-for="n in [7, 30] as const"
            :key="n"
            type="button"
            role="radio"
            :aria-checked="days === n"
            class="h-7 rounded-full px-3 text-[12px] font-semibold"
            :class="days === n ? 'bg-primary text-white' : 'text-muted hover:text-ink'"
            @click="days = n"
          >
            {{ n }} days
          </button>
        </div>
        <RouterLink to="/arcade/reports"><UiButton variant="secondary" :icon="RiFileChartLine">Reports</UiButton></RouterLink>
      </template>
    </PageHeader>

    <DataState v-if="dash.isPending.value" message="Loading today's numbers" />
    <DataState v-else-if="dash.isError.value" kind="error" message="The dashboard could not be loaded" retry @retry="dash.refetch()" />
    <div v-else-if="d" class="grid gap-4">
      <section class="grid grid-cols-4 gap-3 max-[1100px]:grid-cols-2 max-[560px]:grid-cols-1" aria-label="Today">
        <article v-for="kpi in kpis" :key="kpi.label" class="rounded-xl border border-line bg-white p-4">
          <p class="text-[12px] font-semibold text-muted">{{ kpi.label }}</p>
          <p class="mt-1 text-2xl font-bold tracking-tight">{{ kpi.value }}</p>
          <p class="mt-1 text-[11px] text-muted">{{ kpi.sub }}</p>
        </article>
      </section>

      <div v-if="d.low_balance_wristbands || d.blocked_wristbands || d.today.declined_plays" class="flex flex-wrap gap-2 text-[12px]">
        <RouterLink
          v-if="d.low_balance_wristbands"
          to="/arcade/guests"
          class="inline-flex items-center gap-1.5 rounded-full border border-warning/30 bg-warning-soft px-3 py-1.5 font-semibold text-warning"
        >
          <RiAlertLine class="size-3.5" />{{ count(d.low_balance_wristbands) }} wristbands running low
        </RouterLink>
        <span
          v-if="d.blocked_wristbands"
          class="inline-flex items-center gap-1.5 rounded-full border border-danger/30 bg-danger-soft px-3 py-1.5 font-semibold text-danger"
        >
          <RiProhibitedLine class="size-3.5" />{{ count(d.blocked_wristbands) }} blocked
        </span>
        <span v-if="d.today.declined_plays" class="inline-flex items-center rounded-full border border-line bg-white px-3 py-1.5 text-muted">
          {{ count(d.today.declined_plays) }} declined swipes today
        </span>
      </div>

      <section class="rounded-xl border border-line bg-white p-4">
        <div class="mb-1 flex items-baseline justify-between gap-2">
          <h2 class="text-[14px] font-bold">Recharges vs plays</h2>
          <span class="text-[11px] text-muted">Last {{ d.days }} days, {{ d.timezone }}</span>
        </div>
        <TrendChart :rows="d.daily" />
      </section>

      <div class="grid grid-cols-[3fr_2fr] gap-4 max-[1000px]:grid-cols-1">
        <section class="rounded-xl border border-line bg-white p-4">
          <h2 class="mb-3 text-[14px] font-bold">Top games <span class="font-normal text-muted">· {{ d.days }} days</span></h2>
          <DataState v-if="!d.top_games.length" kind="empty" message="No plays in this period yet" />
          <ol v-else class="grid gap-2.5">
            <li v-for="(game, i) in d.top_games" :key="game.game_id" class="grid grid-cols-[1.25rem_1fr_auto] items-center gap-x-3 text-[12px]">
              <span class="text-muted">{{ i + 1 }}</span>
              <div class="min-w-0">
                <div class="flex items-baseline justify-between gap-2">
                  <span class="truncate font-semibold">{{ game.name }}</span>
                  <span class="shrink-0 text-[11px] text-muted">{{ CATEGORY_LABELS[game.category] ?? game.category }} · {{ count(game.plays) }} plays</span>
                </div>
                <div class="mt-1 h-1.5 rounded-full bg-subtle">
                  <div class="h-full rounded-full" :style="{ width: `${(game.value_minor / maxGame) * 100}%`, background: SERIES[0] }" />
                </div>
              </div>
              <span class="w-20 text-right font-semibold">{{ inr(game.value_minor) }}</span>
            </li>
          </ol>
        </section>

        <div class="grid content-start gap-4">
          <section class="rounded-xl border border-line bg-white p-4">
            <h2 class="mb-3 text-[14px] font-bold">Busiest hours <span class="font-normal text-muted">· {{ d.days }} days</span></h2>
            <HoursChart :rows="d.busiest_hours" />
          </section>
          <section class="rounded-xl border border-line bg-white p-4">
            <div class="mb-3 flex items-baseline justify-between">
              <h2 class="text-[14px] font-bold">How guests pay <span class="font-normal text-muted">· {{ d.days }} days</span></h2>
              <span class="text-[12px] font-semibold">{{ inr(methodTotal) }}</span>
            </div>
            <div class="flex h-3 gap-0.5 overflow-hidden rounded-full bg-subtle" role="img" :aria-label="methods.map((m) => `${m.label} ${pct(m.share)}`).join(', ')">
              <div v-for="m in methods.filter((x) => x.share > 0)" :key="m.method" :style="{ width: pct(m.share), background: m.color }" :title="`${m.label}: ${inr(m.amount)}`" />
            </div>
            <ul class="mt-3 grid gap-1.5 text-[12px]">
              <li v-for="m in methods" :key="m.method" class="flex items-center gap-2">
                <span class="size-2.5 rounded-sm" :style="{ background: m.color }" />
                <span class="font-semibold">{{ m.label }}</span>
                <span class="text-muted">{{ count(m.count) }} recharges</span>
                <span class="ml-auto font-semibold">{{ inr(m.amount) }}</span>
                <span class="w-10 text-right text-muted">{{ pct(m.share) }}</span>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>
