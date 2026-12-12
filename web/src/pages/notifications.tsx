import { AlertOctagon, BellOff, CheckCircle2, ClipboardCheck, EyeOff, Truck, UserPlus, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { type Alert, type AlertCategory, type Priority, useAlerts } from "@/api/alerts";
import { type Proposal, useProposals, useSettings } from "@/api/queries";
import { StatCard, StatGrid } from "@/components/kpi";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { ProposalDialog } from "@/components/proposal-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn, formatDateTime } from "@/lib/utils";

const DISMISSED_KEY = "hackpilot.notifications.dismissed";

const ICON: Record<AlertCategory, React.ReactNode> = {
  "Pending approval": <ClipboardCheck />,
  "Critical alert": <AlertOctagon />,
  "Agent failure": <XCircle />,
  Logistics: <Truck />,
  Registration: <UserPlus />,
};

const PRIORITY_TONE: Record<Priority, "escalated" | "amber" | "neutral"> = { critical: "escalated", high: "amber", normal: "neutral" };

/** Dismissed ids live only in this browser: hiding a notice never changes the event's data. */
function useDismissed() {
  const [ids, setIds] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(DISMISSED_KEY) ?? "[]") as string[];
    } catch {
      return [];
    }
  });
  const save = (next: string[]) => {
    setIds(next);
    localStorage.setItem(DISMISSED_KEY, JSON.stringify(next));
  };
  return { ids, dismiss: (id: string) => save([...ids, id]), restore: () => save([]) };
}

export function NotificationsPage() {
  const alerts = useAlerts();
  const pending = useProposals("PENDING");
  const settings = useSettings();
  const dismissed = useDismissed();
  const [category, setCategory] = useState<"all" | AlertCategory>("all");
  const [open, setOpen] = useState<{ p: Proposal; reject: boolean } | null>(null);

  const visible = alerts.items.filter((a) => !dismissed.ids.includes(a.id));
  const shown = category === "all" ? visible : visible.filter((a) => a.category === category);
  const count = (c: AlertCategory) => visible.filter((a) => a.category === c).length;
  const proposalFor = (a: Alert) => pending.data?.find((p) => p.id === a.proposalId);
  const hidden = alerts.items.length - visible.length;

  return (
    <>
      <PageHeader
        title="Notifications"
        description="Everything that needs you: approvals, escalations, failures and data problems. Items clear when their cause is resolved."
        actions={
          hidden > 0 && (
            <Button variant="ghost" onClick={dismissed.restore}>
              Show {hidden} dismissed
            </Button>
          )
        }
      />
      <StatGrid className="mb-5">
        <StatCard label="Pending approvals" value={count("Pending approval")} icon={ClipboardCheck} tone={count("Pending approval") ? "warning" : undefined} />
        <StatCard label="Critical alerts" value={count("Critical alert")} icon={AlertOctagon} tone={count("Critical alert") ? "error" : undefined} />
        <StatCard label="Agent failures" value={count("Agent failure")} icon={XCircle} tone={count("Agent failure") ? "error" : undefined} />
        <StatCard label="Logistics updates" value={count("Logistics")} icon={Truck} />
        <StatCard label="Registration alerts" value={count("Registration")} icon={UserPlus} />
      </StatGrid>

      <Tabs value={category} onValueChange={(v) => setCategory(v as typeof category)}>
        <TabsList className="mb-4">
          <TabsTrigger value="all">All ({visible.length})</TabsTrigger>
          {(["Pending approval", "Critical alert", "Agent failure", "Logistics", "Registration"] as const).map((c) => (
            <TabsTrigger key={c} value={c}>
              {c}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      {alerts.error ? (
        <ErrorState error={alerts.error} />
      ) : alerts.isPending ? (
        <Loading rows={5} />
      ) : shown.length === 0 ? (
        <EmptyState title="You're all caught up" action={<CheckCircle2 className="size-5 text-confirmed" />}>
          Nothing needs you in this category right now.
        </EmptyState>
      ) : (
        <ul className="divide-y overflow-hidden rounded-xl border bg-card">
          {shown.map((a) => {
            const p = proposalFor(a);
            return (
              <li key={a.id} className="flex flex-wrap items-start gap-3 px-4 py-3.5 sm:flex-nowrap">
                <span
                  className={cn(
                    "grid size-8 shrink-0 place-items-center rounded-lg border [&_svg]:size-4",
                    a.priority === "critical" ? "border-escalated/40 bg-escalated/10 text-[#f87171]" : a.priority === "high" ? "border-amber/40 bg-amber/10 text-[#fbbf24]" : "bg-sidebar text-muted-foreground",
                  )}
                >
                  {ICON[a.category]}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-[13px] font-medium">{a.title}</p>
                    <Badge tone={PRIORITY_TONE[a.priority]} className="capitalize">
                      {a.priority}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-xs text-muted-foreground">{a.detail}</p>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    {a.category} · {settings.data?.event_name ?? "this event"}
                    {a.at && ` · ${formatDateTime(a.at)}`}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  {p ? (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => setOpen({ p, reject: false })}>
                        Review
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setOpen({ p, reject: true })}>
                        Reject
                      </Button>
                      <Button size="sm" onClick={() => setOpen({ p, reject: false })}>
                        Approve
                      </Button>
                    </>
                  ) : (
                    <Button size="sm" variant="outline" asChild>
                      <Link to={a.to}>{a.action}</Link>
                    </Button>
                  )}
                  <Button size="icon" variant="ghost" className="size-8" onClick={() => dismissed.dismiss(a.id)} aria-label={`Dismiss ${a.title}`} title="Dismiss (this browser only)">
                    <EyeOff />
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <p className="mt-3 flex items-center gap-1.5 text-xs text-muted-foreground">
        <BellOff className="size-3.5" /> Dismissing hides a notice in this browser only. It does not approve, reject or change anything.
      </p>
      {open && <ProposalDialog proposal={open.p} startRejecting={open.reject} onClose={() => setOpen(null)} />}
    </>
  );
}
