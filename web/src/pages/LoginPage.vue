<script setup lang="ts">
import { RiGamepadLine, RiLockPasswordLine } from "@remixicon/vue";
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError } from "../api/client";
import { homePath } from "../arcade/roles";
import { useAuth } from "../auth/useAuth";
import { brand } from "../brand";
import BrandMark from "../components/BrandMark.vue";
import FormField from "../components/FormField.vue";
import UiButton from "../components/UiButton.vue";

const { login, permissions } = useAuth();
const route = useRoute();
const router = useRouter();
const email = ref("");
const password = ref("");
const error = ref("");
const submitting = ref(false);

async function submit() {
  error.value = "";
  submitting.value = true;
  try {
    await login(email.value, password.value);
    // Keep deep links; otherwise go to the signed-in role's home screen.
    await router.replace(route.path === "/" ? homePath(permissions.value) : route.fullPath);
  } catch (caught) {
    error.value =
      caught instanceof ApiError ? caught.message : "Sign in could not be completed";
  } finally {
    submitting.value = false;
  }
}

function useDemo(demoEmail: string) {
  email.value = demoEmail;
  password.value = brand.demoPassword;
  void submit();
}
</script>

<template>
  <main class="grid min-h-screen grid-cols-[minmax(280px,.75fr)_minmax(420px,1.25fr)] bg-white max-[760px]:grid-cols-1">
    <section class="relative flex flex-col justify-center overflow-hidden bg-sidebar p-[clamp(36px,7vw,96px)] text-white max-[760px]:min-h-[220px] max-[760px]:p-[34px]">
      <div
        aria-hidden="true"
        class="pointer-events-none absolute -right-24 -top-24 size-80 rounded-full bg-primary/30 blur-3xl"
      />
      <div class="mb-[22px] max-[760px]:mb-3.5">
        <BrandMark size="lg" />
      </div>
      <h1 class="text-[32px] font-bold max-[760px]:text-[26px]">{{ brand.name }}</h1>
      <p class="mt-2 text-[13px] text-[#b8bec4]">{{ brand.tagline }}</p>
      <ul class="mt-8 grid gap-2 text-[12px] text-[#d8dde1] max-[760px]:hidden">
        <li>QR wristbands and cashless play credit</li>
        <li>Counter recharges by cash, card or UPI</li>
        <li>Live game floor, reports and owner dashboard</li>
      </ul>
    </section>
    <section class="grid place-items-center p-8 max-[760px]:items-start max-[760px]:p-[34px_22px]">
      <div class="grid w-full max-w-[380px] gap-6">
        <form class="grid gap-[18px]" @submit.prevent="submit">
          <div class="mb-2 flex items-start gap-3">
            <RiLockPasswordLine aria-hidden="true" class="size-[22px] text-primary" />
            <div>
              <h2 class="text-xl font-bold">Staff sign in</h2>
              <p class="mt-1 text-[11px] text-muted">Use the account your venue manager created.</p>
            </div>
          </div>
          <FormField label="Email">
            <input v-model="email" type="email" autocomplete="username" required />
          </FormField>
          <FormField label="Password">
            <input v-model="password" type="password" autocomplete="current-password" required />
          </FormField>
          <p v-if="error" class="text-[12px] text-danger" role="alert">{{ error }}</p>
          <UiButton type="submit" :disabled="submitting">
            {{ submitting ? "Signing in..." : "Sign in" }}
          </UiButton>
        </form>
        <div v-if="brand.demoLogins.length" class="grid gap-2 border-t border-line pt-5">
          <p class="text-[11px] font-semibold uppercase tracking-wide text-muted">Demo accounts</p>
          <div class="grid grid-cols-3 gap-2 max-[420px]:grid-cols-1">
            <button
              v-for="demo in brand.demoLogins"
              :key="demo.email"
              type="button"
              class="flex flex-col items-start gap-1 rounded-md border border-line bg-subtle px-3 py-2.5 text-left transition-colors hover:border-primary hover:bg-white disabled:opacity-55"
              :disabled="submitting"
              @click="useDemo(demo.email)"
            >
              <RiGamepadLine aria-hidden="true" class="size-4 text-primary" />
              <span class="text-[12px] font-semibold text-ink">{{ demo.role }}</span>
            </button>
          </div>
        </div>
      </div>
    </section>
  </main>
</template>
