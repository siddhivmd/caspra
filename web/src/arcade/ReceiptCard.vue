<script setup lang="ts">
import { brand } from "../brand";
import type { RechargeOut } from "./api";
import { dateTime, inr, METHOD_LABELS } from "./format";

defineProps<{ recharge: RechargeOut }>();
</script>

<template>
  <div class="receipt mx-auto w-full max-w-[320px] bg-white font-mono text-[12px] leading-5 text-ink">
    <div class="text-center">
      <strong class="block font-sans text-[15px]">{{ brand.venueName }}</strong>
      <span class="text-muted">Recharge receipt</span>
    </div>
    <div class="my-3 border-t border-dashed border-line-strong" />
    <dl class="grid grid-cols-[auto_1fr] gap-x-3 [&>dd]:text-right">
      <dt>Receipt</dt>
      <dd>{{ recharge.receipt_no }}</dd>
      <dt>Date</dt>
      <dd>{{ dateTime(recharge.paid_at ?? recharge.created_at) }}</dd>
      <dt>Guest</dt>
      <dd class="truncate">{{ recharge.customer_name ?? "-" }}</dd>
      <template v-if="recharge.child_name">
        <dt>Child</dt>
        <dd class="truncate">{{ recharge.child_name }}</dd>
      </template>
      <dt>Wristband</dt>
      <dd>{{ recharge.card_uid ?? "-" }}</dd>
    </dl>
    <div class="my-3 border-t border-dashed border-line-strong" />
    <dl class="grid grid-cols-[auto_1fr] gap-x-3 [&>dd]:text-right">
      <dt>{{ recharge.pack_name ? `${recharge.pack_name} pack` : "Custom recharge" }}</dt>
      <dd>{{ inr(recharge.paid_minor) }}</dd>
      <template v-if="recharge.bonus_minor > 0">
        <dt>Bonus credit</dt>
        <dd>+{{ inr(recharge.bonus_minor) }}</dd>
      </template>
      <dt class="font-bold">Credit added</dt>
      <dd class="font-bold">{{ inr(recharge.total_credit_minor) }}</dd>
      <dt>Paid by</dt>
      <dd>
        {{ METHOD_LABELS[recharge.payment_method] }}
        <span v-if="recharge.mock_upi_ref" class="block text-[10px] text-muted">
          {{ recharge.mock_upi_ref }}
        </span>
      </dd>
      <dt>New balance</dt>
      <dd>{{ inr(recharge.balance_after_minor) }}</dd>
    </dl>
    <div class="my-3 border-t border-dashed border-line-strong" />
    <p class="text-center text-[11px] text-muted">
      Served by {{ recharge.staff_name ?? "counter" }}. Credit is valid at every game on the
      floor. Have fun!
    </p>
  </div>
</template>
