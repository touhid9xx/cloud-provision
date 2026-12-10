import type { MetadataRoute } from "next";

import { siteDescription, siteName, themeColorLight } from "@/lib/site";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: siteName,
    short_name: "CloudProvision",
    description: siteDescription,
    id: "/",
    start_url: "/",
    display: "standalone",
    background_color: "#FDFBF7",
    theme_color: themeColorLight,
    icons: [
      {
        src: "/icon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
    ],
  };
}
