import { Badge } from "@/components/ui/badge";
import type { RequestStatus } from "@/lib/api";

const LABELS: Record<RequestStatus, string> = {
  pending_approval: "Pending approval",
  approved: "Approved",
  rejected: "Rejected",
  executing: "Executing",
  executed: "Executed",
  failed: "Failed",
};

const VARIANTS: Record<
  RequestStatus,
  "secondary" | "default" | "destructive" | "outline"
> = {
  pending_approval: "secondary",
  approved: "outline",
  rejected: "destructive",
  executing: "secondary",
  executed: "default",
  failed: "destructive",
};

export function RequestStatusBadge({ status }: { status: RequestStatus }) {
  return <Badge variant={VARIANTS[status]}>{LABELS[status]}</Badge>;
}
