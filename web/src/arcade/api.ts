import { apiRequest, refreshAccessToken, toQuery, type Schemas } from "../api/client";

const BASE = "/admin/api/v1/arcade";

export type GameOut = Schemas["GameOut"];
export type GameCreate = Schemas["GameCreate"];
export type GameUpdate = Schemas["GameUpdate"];
export type GameCategory = Schemas["GameCategory"];
export type PackOut = Schemas["PackOut"];
export type GuestSummary = Schemas["GuestSummaryOut"];
export type GuestDetail = Schemas["GuestDetailOut"];
export type GuestCreate = Schemas["GuestCreate"];
export type GuestFilter = "all" | "low_balance" | "blocked";
export type RechargeOut = Schemas["RechargeOut"];
export type PaymentMethod = Schemas["PaymentMethod"];
export type PlayOut = Schemas["PlayOut"];
export type PlayResult = Schemas["PlayResultOut"];
export type DashboardOut = Schemas["DashboardOut"];
export type SalesReport = Schemas["ArcadeSalesReportOut"];

function post<T>(path: string, body?: unknown) {
  return apiRequest<T>(`${BASE}${path}`, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function patch<T>(path: string, body: unknown) {
  return apiRequest<T>(`${BASE}${path}`, { method: "PATCH", body: JSON.stringify(body) });
}

export const arcadeApi = {
  games: () => apiRequest<GameOut[]>(`${BASE}/games`),
  createGame: (payload: GameCreate) => post<GameOut>("/games", payload),
  updateGame: (id: string, payload: GameUpdate) => patch<GameOut>(`/games/${id}`, payload),

  createPack: (payload: Schemas["PackCreate"]) => post<PackOut>("/packs", payload),
  updatePack: (id: string, payload: Schemas["PackUpdate"]) => patch<PackOut>(`/packs/${id}`, payload),
  // Caspra core device API: take a game's mock reader offline or back online.
  setReaderStatus: (deviceId: string, status: "active" | "inactive") =>
    apiRequest<Schemas["DeviceOut"]>(`/admin/api/v1/devices/${deviceId}/status`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  packs: (activeOnly = true) =>
    apiRequest<PackOut[]>(`${BASE}/packs${toQuery({ active_only: activeOnly })}`),

  guests: (params: { q?: string; filter?: GuestFilter; limit?: number; offset?: number }) =>
    apiRequest<Schemas["GuestListOut"]>(`${BASE}/guests${toQuery(params)}`),
  guest: (id: string) => apiRequest<GuestDetail>(`${BASE}/guests/${id}`),
  createGuest: (payload: GuestCreate) => post<GuestDetail>("/guests", payload),
  blockBand: (id: string) => post<GuestDetail>(`/guests/${id}/wristband/block`),
  unblockBand: (id: string) => post<GuestDetail>(`/guests/${id}/wristband/unblock`),
  refundPlay: (playId: string, reason: string) =>
    post<PlayOut>(`/plays/${playId}/refund`, { reason }),
  issueWristband: (id: string, blockExisting = true) =>
    post<GuestDetail>(`/guests/${id}/wristbands`, { block_existing: blockExisting }),

  recharges: (customerId?: string, limit = 25) =>
    apiRequest<Schemas["RechargeListOut"]>(
      `${BASE}/recharges${toQuery({ customer_id: customerId, limit })}`,
    ),
  createRecharge: (payload: Schemas["RechargeCreate"]) => post<RechargeOut>("/recharges", payload),
  markPaidMock: (id: string) => post<RechargeOut>(`/recharges/${id}/mock-mark-paid`),
  cancelRecharge: (id: string) => post<RechargeOut>(`/recharges/${id}/cancel`),

  play: (gameId: string, cardUid: string) =>
    post<PlayResult>("/simulate/play", { game_id: gameId, card_uid: cardUid }),
  // MOCK pay-at-the-game UPI top-up, available to floor staff.
  readerTopup: (cardUid: string, packId: string) =>
    post<RechargeOut>("/simulate/topup", { card_uid: cardUid, pack_id: packId }),
  readerTopupPaid: (id: string) => post<RechargeOut>(`/simulate/topup/${id}/mock-mark-paid`),
  readerTopupCancel: (id: string) => post<RechargeOut>(`/simulate/topup/${id}/cancel`),
  plays: (params: { limit?: number; game_id?: string; customer_id?: string } = {}) =>
    apiRequest<Schemas["PlayListOut"]>(`${BASE}/plays${toQuery(params)}`),

  dashboard: (days: number) =>
    apiRequest<DashboardOut>(`${BASE}/reports/dashboard${toQuery({ days })}`),
  sales: (dateFrom: string, dateTo: string) =>
    apiRequest<SalesReport>(
      `${BASE}/reports/sales${toQuery({ date_from: dateFrom, date_to: dateTo })}`,
    ),
};

/** Download the sales CSV with the current access token (a plain link would not carry it). */
export async function downloadSalesCsv(kind: "daily" | "games", dateFrom: string, dateTo: string) {
  const url = `${BASE}/reports/sales.csv${toQuery({ kind, date_from: dateFrom, date_to: dateTo })}`;
  const fetchCsv = (token: string | null) =>
    fetch(url, {
      credentials: "include",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  // The access token lives in memory inside the API client; a refresh returns a fresh one.
  const response = await fetchCsv(await refreshAccessToken());
  if (!response.ok) throw new Error("The report could not be exported");
  const blob = await response.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `arcade-${kind}-${dateFrom}-to-${dateTo}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
