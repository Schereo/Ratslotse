import type { MetadataRoute } from "next";
import { robotsRules } from "@/lib/robots";

// The rules and their reasons: lib/robots.ts.
export default function robots(): MetadataRoute.Robots {
  return robotsRules(process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev");
}
