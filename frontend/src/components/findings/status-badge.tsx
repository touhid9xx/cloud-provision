import { Badge } from "@/components/ui/badge";
import type { FindingStatus } from "@/lib/api";

const VARIANTS: Record<FindingStatus, "destructive" | "secondary" | "outline"> = {
  open: "destructive",
  acknowledged: "secondary",
  closed: "outline",
};

export function FindingStatusBadge({ status }: { status: FindingStatus }) {
  return <Badge variant={VARIANTS[status]}>{status}</Badge>;
}
