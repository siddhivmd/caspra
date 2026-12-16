import { nextTick, ref } from "vue";

import type { RechargeOut } from "./api";

export type PrintJob =
  | {
      kind: "wristband";
      uid: string;
      guestName?: string | null;
      childName?: string | null;
    }
  | { kind: "receipt"; recharge: RechargeOut };

/** The job PrintHost renders into the print-only area. */
export const printJob = ref<PrintJob | null>(null);

export async function printNow(job: PrintJob) {
  printJob.value = job;
  await nextTick();
  // QR codes render asynchronously; give them a frame before opening the dialog.
  await new Promise((resolve) => setTimeout(resolve, 150));
  window.print();
  printJob.value = null;
}
