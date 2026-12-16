<script setup lang="ts">
import type { ChartData, ChartOptions } from "chart.js";
import { computed } from "vue";
import { Line } from "vue-chartjs";

import { AXIS, SERIES, TOOLTIP } from "./charts";
import { inr, inrCompact, shortDay } from "./format";

const props = defineProps<{ rows: { day: string; recharge_minor: number; play_minor: number }[] }>();

const LABELS = ["Recharges sold", "Played on games"];

const data = computed<ChartData<"line">>(() => ({
  labels: props.rows.map((r) => shortDay(r.day)),
  datasets: [
    { label: LABELS[0], data: props.rows.map((r) => r.recharge_minor), borderColor: SERIES[0], backgroundColor: SERIES[0] },
    { label: LABELS[1], data: props.rows.map((r) => r.play_minor), borderColor: SERIES[1], backgroundColor: SERIES[1] },
  ].map((d) => ({ ...d, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.3 })),
}));

const options: ChartOptions<"line"> = {
  responsive: true,
  maintainAspectRatio: false,
  interaction: { mode: "index", intersect: false },
  plugins: {
    legend: { display: false },
    tooltip: { ...TOOLTIP, callbacks: { label: (c) => ` ${c.dataset.label}: ${inr(c.parsed.y ?? 0)}` } },
  },
  scales: {
    x: { grid: { display: false }, ticks: { color: AXIS.tick, font: AXIS.font, maxTicksLimit: 10, autoSkip: true } },
    y: {
      beginAtZero: true,
      border: { display: false },
      grid: { color: AXIS.grid },
      ticks: { color: AXIS.tick, font: AXIS.font, maxTicksLimit: 5, callback: (v) => inrCompact(Number(v)) },
    },
  },
};
</script>

<template>
  <div>
    <ul class="mb-3 flex flex-wrap gap-4 text-[12px] text-muted">
      <li v-for="(label, i) in LABELS" :key="label" class="flex items-center gap-1.5">
        <span class="h-0.5 w-4 rounded-full" :style="{ background: SERIES[i] }" />{{ label }}
      </li>
    </ul>
    <div class="h-64">
      <Line :data="data" :options="options" aria-label="Daily recharges sold and value played" role="img" />
    </div>
  </div>
</template>
