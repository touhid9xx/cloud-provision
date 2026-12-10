import { Badge } from "@/components/ui/badge";
import type { RequestStatus } from "@/lib/api";

const LABELS: Record<RequestStatus, string> = {
  pending_approval: "Pending approval",
  approved: "Approved",
  rejected: "Rejected",
};

const VARIANTS: Record<RequestStatus, "secondary" | "default" | "destructive"> = {
  pending_approval: "secondary",
  approved: "default",
  rejected: "destructive",
};

export function RequestStatusBadge({ status }: { status: RequestStatus }) {
  return <Badge variant={VARIANTS[status]}>{LABELS[status]}</Badge>;
}
