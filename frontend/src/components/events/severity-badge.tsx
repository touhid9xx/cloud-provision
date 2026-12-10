import { Badge } from "@/components/ui/badge";
import type { Severity } from "@/lib/api";

const VARIANTS: Record<Severity, "destructive" | "default" | "secondary" | "outline"> = {
  critical: "destructive",
  high: "destructive",
  medium: "default",
  low: "secondary",
  info: "outline",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <Badge variant={VARIANTS[severity]}>{severity}</Badge>;
}
