// Product branding. Rename the product, swap the logo or change the primary colour here;
// nothing else in the app hard-codes them.
export const brand = {
  name: "ArcadeOS",
  tagline: "Play-centre management",
  // Letter shown in the square logo mark when logoUrl is empty.
  logoMark: "A",
  // Optional logo image, e.g. "/brand/logo.svg" placed in web/public/brand/.
  logoUrl: "",
  primary: "#6d28d9",
  primaryHover: "#5b21b6",
  // Shown on wristbands and receipts.
  venueName: "Jhoola Play Centre",
  currency: "INR",
  locale: "en-IN",
  // One-click sign-in buttons on the login page, for demos only. Set to [] to hide them.
  demoLogins: [
    { role: "Owner", email: "owner@arcadeos.demo" },
    { role: "Counter staff", email: "counter@arcadeos.demo" },
    { role: "Floor staff", email: "floor@arcadeos.demo" },
  ],
  demoPassword: "ArcadeDemo@2026",
} as const;

export function applyBrand() {
  const root = document.documentElement.style;
  root.setProperty("--color-primary", brand.primary);
  root.setProperty("--color-primary-hover", brand.primaryHover);
  document.title = `${brand.name} · ${brand.tagline}`;
}
