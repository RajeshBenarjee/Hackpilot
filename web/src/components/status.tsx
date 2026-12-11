import { Badge, type BadgeTone } from "@/components/ui/badge";

const TONES: Record<string, BadgeTone> = {
  // arrival
  CONFIRMED: "confirmed",
  DELAYED: "amber",
  ESCALATED: "escalated",
  CALLING: "rail",
  NO_ANSWER: "amber",
  PENDING: "neutral",
  // proposals
  EXECUTED: "confirmed",
  FAILED: "escalated",
  REJECTED: "neutral",
  // posts
  PROPOSED: "amber",
  SCHEDULED: "rail",
  PUBLISHED: "confirmed",
  CANCELLED: "neutral",
};

const LABELS: Record<string, string> = {
  CONFIRMED: "Confirmed",
  DELAYED: "Delayed",
  ESCALATED: "Escalated",
  CALLING: "Calling",
  NO_ANSWER: "No answer",
  PENDING: "Pending",
  EXECUTED: "Done",
  FAILED: "Failed",
  REJECTED: "Rejected",
  PROPOSED: "Waiting for approval",
  SCHEDULED: "Scheduled",
  PUBLISHED: "Published",
  CANCELLED: "Cancelled",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={TONES[status] ?? "neutral"}>{LABELS[status] ?? status}</Badge>;
}

const KINDS: Record<string, string> = {
  "arrival.bot_invite": "Bot invites",
  "judging.panels": "Judging panels",
  "judging.publish_results": "Publish results",
  "logistics.pickup_plan": "Pickup plan",
  "logistics.pickup_replan": "Pickup re-plan",
  "logistics.room_plan": "Room plan",
  "postevent.certificates": "Certificates",
  "postevent.feedback_reminders": "Feedback reminders",
  "promotion.publish_post": "Post",
  "promotion.strategy_adjustment": "Promotion change",
  "registration.purge_raw": "Purge raw data",
};

export function kindLabel(kind: string): string {
  return KINDS[kind] ?? kind;
}
