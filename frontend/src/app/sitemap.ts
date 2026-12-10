import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site";

export default function sitemap(): MetadataRoute.Sitemap {
  const lastModified = new Date();
  return [
    { url: `${siteUrl}/`, lastModified, changeFrequency: "weekly", priority: 1 },
    { url: `${siteUrl}/login`, lastModified, changeFrequency: "yearly", priority: 0.8 },
    { url: `${siteUrl}/register`, lastModified, changeFrequency: "yearly", priority: 0.8 },
  ];
}
