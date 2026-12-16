import { brand } from "../brand";

const rupees = new Intl.NumberFormat(brand.locale, {
  style: "currency",
  currency: brand.currency,
  maximumFractionDigits: 0,
});
const rupeesPaise = new Intl.NumberFormat(brand.locale, {
  style: "currency",
  currency: brand.currency,
  minimumFractionDigits: 2,
});
const compact = new Intl.NumberFormat(brand.locale, {
  style: "currency",
  currency: brand.currency,
  notation: "compact",
  maximumFractionDigits: 1,
});

/** Paise to "₹1,250" (adds paise only when there are any). */
export function inr(minor: number | null | undefined) {
  if (minor === null || minor === undefined) return "-";
  return (minor % 100 === 0 ? rupees : rupeesPaise).format(minor / 100);
}

/** Paise to "₹1.2L" style for chart axes and KPI tiles. */
export function inrCompact(minor: number) {
  return compact.format(minor / 100);
}

export function count(value: number) {
  return new Intl.NumberFormat(brand.locale).format(value);
}

export function dateTime(value: string | null | undefined) {
  if (!value) return "-";
  return new Intl.DateTimeFormat(brand.locale, {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

export function shortDay(value: string) {
  return new Intl.DateTimeFormat(brand.locale, { day: "numeric", month: "short" }).format(
    new Date(`${value}T00:00:00`),
  );
}

export function ago(value: string, now = Date.now()) {
  const seconds = Math.max(0, Math.round((now - new Date(value).getTime()) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return dateTime(value);
}

export function hourLabel(hour: number) {
  const suffix = hour < 12 ? "am" : "pm";
  return `${hour % 12 === 0 ? 12 : hour % 12}${suffix}`;
}

export function isoDate(date: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export const METHOD_LABELS: Record<string, string> = { cash: "Cash", card: "Card", upi: "UPI" };

export const CATEGORY_LABELS: Record<string, string> = {
  racing: "Racing",
  shooting: "Shooting",
  sports: "Sports",
  redemption: "Redemption",
  kiddie: "Kiddie",
  vr: "VR",
  classic: "Classic",
};

/** "+917015688459" -> "+91 70156 88459"; other formats pass through unchanged. */
export function phone(value: string | null | undefined) {
  if (!value) return "-";
  const match = /^\+91(\d{5})(\d{5})$/.exec(value);
  return match ? `+91 ${match[1]} ${match[2]}` : value;
}
