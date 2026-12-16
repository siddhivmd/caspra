<script setup lang="ts">
import { RiCameraOffLine } from "@remixicon/vue";
import { Html5Qrcode } from "html5-qrcode";
import { onBeforeUnmount, onMounted, ref } from "vue";

const emit = defineEmits<{ scanned: [value: string] }>();

const elementId = `qr-reader-${Math.random().toString(36).slice(2, 9)}`;
const status = ref<"starting" | "scanning" | "error">("starting");
const error = ref("");
let scanner: Html5Qrcode | null = null;
let done = false;

function describe(caught: unknown) {
  const text = String(caught);
  if (text.includes("NotAllowed") || text.includes("Permission")) {
    return "Camera permission was denied. Allow camera access, or pick the wristband from the list.";
  }
  if (!window.isSecureContext) {
    return "The camera needs a secure page (https or localhost). Pick the wristband from the list instead.";
  }
  if (text.includes("NotFound") || text.includes("Requested device not found")) {
    return "No camera was found on this device. Pick the wristband from the list instead.";
  }
  return "The camera could not be started. Pick the wristband from the list instead.";
}

onMounted(async () => {
  try {
    scanner = new Html5Qrcode(elementId, false);
    await scanner.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 220, height: 220 } },
      (decoded) => {
        if (done) return;
        done = true;
        emit("scanned", decoded.trim());
      },
      () => undefined,
    );
    status.value = "scanning";
  } catch (caught) {
    status.value = "error";
    error.value = describe(caught);
  }
});

onBeforeUnmount(() => {
  if (scanner?.isScanning) void scanner.stop().catch(() => undefined);
});
</script>

<template>
  <div class="grid gap-2">
    <div
      class="relative aspect-[4/3] w-full overflow-hidden rounded-lg bg-[#111827] [&_video]:size-full [&_video]:object-cover"
    >
      <div :id="elementId" class="size-full" />
      <div
        v-if="status === 'starting'"
        class="absolute inset-0 grid place-items-center text-[12px] text-white/80"
      >
        Starting camera...
      </div>
      <div
        v-if="status === 'error'"
        class="absolute inset-0 grid place-items-center p-6 text-center text-[12px] text-white/90"
        role="alert"
      >
        <span class="grid justify-items-center gap-2">
          <RiCameraOffLine aria-hidden="true" class="size-8" />
          {{ error }}
        </span>
      </div>
    </div>
    <p v-if="status === 'scanning'" class="text-center text-[11px] text-muted">
      Hold the wristband QR inside the square.
    </p>
  </div>
</template>
