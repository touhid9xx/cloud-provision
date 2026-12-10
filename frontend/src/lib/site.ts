/** Site identity shared by metadata, sitemap, robots and the web manifest. */

export const siteName = "Cloud Provision Portal";

export const siteDescription =
  "Secure event-driven observability accelerator and self-service infrastructure provisioning portal: security events, enrichment, triage and approved Terraform provisioning in one place.";

export const siteUrl = (
  process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"
).replace(/\/$/, "");

/** Kashmiri Apple Red (see globals.css), as hex for theme-color metas. */
export const themeColorLight = "#B01E28";
export const themeColorDark = "#C93A44";
