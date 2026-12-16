<script setup lang="ts">
import type { ChartData, ChartOptions } from "chart.js";
import { computed } from "vue";
import { Bar } from "vue-chartjs";

import { AXIS, SERIES, TOOLTIP } from "./charts";
import { count, hourLabel } from "./format";

const props = defineProps<{ rows: { hour: number; plays: number }[] }>();

// Show opening hours only: trim the empty hours either side of the first and last play.
const open = computed(() => {
  const first = props.rows.findIndex((r) => r.plays > 0);
  if (first < 0) return props.rows;
  const last = props.rows.length - 1 - [...props.rows].reverse().findIndex((r) => r.plays > 0);
  return props.rows.slice(first, last + 1);
});

const data = computed<ChartData<"bar">>(() => ({
  labels: open.value.map((r) => hourLabel(r.hour)),
  datasets: [
    {
      label: "Plays",
      data: open.value.map((r) => r.plays),
      backgroundColor: SERIES[0],
      hoverBackgroundColor: "#1b64be",
      borderRadius: { topLeft: 4, topRight: 4 },
      borderSkipped: "bottom",
      maxBarThickness: 22,
    },
  ],
}));

const options: ChartOptions<"bar"> = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { display: false },
    tooltip: { ...TOOLTIP, callbacks: { label: (c) => ` ${count(c.parsed.y ?? 0)} plays` } },
  },
  scales: {
    x: { grid: { display: false }, ticks: { color: AXIS.tick, font: AXIS.font, autoSkip: true, maxRotation: 0 } },
    y: {
      beginAtZero: true,
      border: { display: false },
      grid: { color: AXIS.grid },
      ticks: { color: AXIS.tick, font: AXIS.font, maxTicksLimit: 4, precision: 0 },
    },
  },
};
</script>

<template>
  <div class="h-52">
    <Bar :data="data" :options="options" aria-label="Plays by hour of day" role="img" />
  </div>
</template>
