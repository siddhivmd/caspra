import { createRouter, createWebHistory } from "vue-router";

import { initializeAuth, useAuth } from "./auth/useAuth";
import { homePath } from "./arcade/roles";
import AppShell from "./components/AppShell.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      component: AppShell,
      children: [
        {
          // Each role lands on its own home: owner dashboard, counter, or game floor.
          path: "",
          component: { render: () => null },
          beforeEnter: () => {
            const { user, permissions } = useAuth();
            return user.value ? homePath(permissions.value) : true;
          },
        },
        {
          path: "arcade",
          component: () => import("./pages/arcade/DashboardPage.vue"),
          meta: { permission: "reports:read" },
        },
        {
          path: "arcade/reports",
          component: () => import("./pages/arcade/ReportsPage.vue"),
          meta: { permission: "reports:read" },
        },
        {
          path: "arcade/counter",
          component: () => import("./pages/arcade/CounterPage.vue"),
          meta: { permission: "arcade:pos" },
        },
        {
          path: "arcade/floor",
          component: () => import("./pages/arcade/FloorPage.vue"),
          meta: { permission: "arcade:play" },
        },
        {
          path: "arcade/guests",
          component: () => import("./pages/arcade/GuestsPage.vue"),
          meta: { permission: "arcade:pos" },
        },
        {
          path: "arcade/guests/:id",
          component: () => import("./pages/arcade/GuestProfilePage.vue"),
          meta: { permission: "arcade:pos" },
        },
        {
          path: "arcade/games",
          component: () => import("./pages/arcade/GamesPage.vue"),
          meta: { permission: "arcade:manage" },
        },
        {
          path: "overview",
          component: () => import("./pages/OverviewPage.vue"),
          meta: { permission: "transactions:read" },
        },
        {
          path: "customers",
          component: () => import("./pages/CustomersPage.vue"),
          meta: { permission: "customers:read" },
        },
        {
          path: "cards",
          component: () => import("./pages/CardsPage.vue"),
          meta: { permission: "cards:read" },
        },
        {
          path: "wallets",
          component: () => import("./pages/WalletsPage.vue"),
          meta: { permission: "wallets:read" },
        },
        {
          path: "transactions",
          component: () => import("./pages/TransactionsPage.vue"),
          meta: { permission: "transactions:read" },
        },
        {
          path: "devices",
          component: () => import("./pages/DevicesPage.vue"),
          meta: { permission: "devices:read" },
        },
        {
          path: "offline",
          component: () => import("./pages/OfflinePage.vue"),
          meta: { permission: "transactions:read" },
        },
        {
          path: "webhooks",
          component: () => import("./pages/WebhooksPage.vue"),
          meta: { permission: "integrations:manage" },
        },
        {
          path: "api-keys",
          component: () => import("./pages/ApiKeysPage.vue"),
          meta: { permission: "integrations:manage" },
        },
        {
          path: "audit",
          component: () => import("./pages/AuditPage.vue"),
          meta: { permission: "audit:read" },
        },
        {
          path: "settings",
          component: () => import("./pages/SettingsPage.vue"),
          meta: { permission: "settings:manage" },
        },
        { path: "notifications", component: () => import("./pages/NotificationsPage.vue") },
        { path: "profile", component: () => import("./pages/ProfilePage.vue") },
      ],
    },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

router.beforeEach(async (to) => {
  await initializeAuth();
  const permission = to.matched.find((record) => record.meta.permission)?.meta
    .permission as string | undefined;
  if (!permission) return true;
  const { user, permissions } = useAuth();
  if (!user.value) return true;
  if (!permissions.value.has(permission)) return { path: "/" };
  return true;
});
