import { kindLabel } from "@/components/status";
import { useLeaders, useProposals, useSyncStatus } from "./queries";

export type Priority = "critical" | "high" | "normal";
export type AlertCategory = "Pending approval" | "Critical alert" | "Agent failure" | "Logistics" | "Registration";

export interface Alert {
  id: string;
  category: AlertCategory;
  priority: Priority;
  title: string;
  detail: string;
  /** ISO time, or "" when the source has none. */
  at: string;
  /** Where the organizer acts on it. */
  to: string;
  action: string;
  proposalId?: string;
}

const RANK: Record<Priority, number> = { critical: 0, high: 1, normal: 2 };

/**
 * Everything that needs the organizer, built only from live API data: pending and failed
 * proposals, escalated / unanswered / delayed team leaders, and a failing form sync.
 * Nothing here is stored; an item disappears when its cause is resolved.
 */
export function useAlerts(enabled = true) {
  const pending = useProposals("PENDING", enabled);
  const failed = useProposals("FAILED", enabled);
  const leaders = useLeaders();
  const sync = useSyncStatus();
  const items: Alert[] = [];

  for (const p of pending.data ?? []) {
    items.push({
      id: `p-${p.id}`,
      category: "Pending approval",
      priority: "high",
      title: p.title,
      detail: `${kindLabel(p.kind)}: ${p.summary}`,
      at: p.created_at,
      to: "/approvals",
      action: "Review",
      proposalId: p.id,
    });
  }
  for (const p of failed.data ?? []) {
    items.push({
      id: `f-${p.id}`,
      category: "Agent failure",
      priority: "critical",
      title: `${kindLabel(p.kind)} failed`,
      detail: p.error || p.title,
      at: p.decided_at ?? p.created_at,
      to: "/audit",
      action: "Open log",
    });
  }
  if (enabled) {
    for (const l of leaders.data ?? []) {
      if (l.status === "ESCALATED" || l.status === "NO_ANSWER" || l.status === "DELAYED") {
        const critical = l.status === "ESCALATED";
        items.push({
          id: `l-${l.row_id}-${l.status}`,
          category: critical ? "Critical alert" : "Logistics",
          priority: critical ? "critical" : "normal",
          title:
            l.status === "ESCALATED"
              ? `${l.group_name}: leader needs a person`
              : l.status === "NO_ANSWER"
                ? `${l.group_name}: leader did not answer`
                : `${l.group_name}: delayed${l.delay_minutes ? ` ${l.delay_minutes} min` : ""}`,
          detail: `${l.name} · ${l.station}${l.notes ? ` · ${l.notes}` : ""}`,
          at: "",
          to: "/arrivals",
          action: "Open board",
        });
      }
    }
  }
  if (enabled && sync.data && !sync.data.ok) {
    items.push({
      id: "sync",
      category: "Registration",
      priority: "high",
      title: "The sign-up form could not be read",
      detail: sync.data.error,
      at: sync.data.at,
      to: "/registrations",
      action: "Open registrations",
    });
  }
  items.sort((a, b) => RANK[a.priority] - RANK[b.priority] || b.at.localeCompare(a.at));
  return {
    items,
    pending: pending.data?.length ?? 0,
    isPending: pending.isPending || leaders.isPending,
    error: pending.error ?? leaders.error ?? null,
  };
}
