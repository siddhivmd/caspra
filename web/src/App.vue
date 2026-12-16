<script setup lang="ts">
import { RiLoader4Line } from "@remixicon/vue";

import PrintHost from "./arcade/PrintHost.vue";
import { useAuth } from "./auth/useAuth";
import { brand } from "./brand";
import LoginPage from "./pages/LoginPage.vue";

const { loading, user } = useAuth();
</script>

<template>
  <div
    v-if="loading"
    class="grid min-h-screen place-items-center bg-subtle text-sm font-semibold text-muted"
    role="status"
  >
    <span class="flex items-center gap-2.5">
      <RiLoader4Line aria-hidden="true" class="size-5 animate-spin" />
      Opening {{ brand.name }}
    </span>
  </div>
  <LoginPage v-else-if="!user" />
  <RouterView v-else />
  <PrintHost />
</template>
