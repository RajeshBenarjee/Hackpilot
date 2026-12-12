import { Link } from "react-router";
import {
  type AuditEntry,
  type Leader,
  useAuditLog,
  useJudgingProgress,
  useLeaders,
  useProposals,
  useRooms,
  useSummary,
} from "@/api/queries";
import { ErrorState, Loading, PageHeader } from "@/components/page";
import { kindLabel, StatusBadge } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, formatDateTime, plural } from "@/lib/utils";

type PhaseState = "done" | "active" | "waiting";

interface Phase {
  name: string;
  to: string;
  state: PhaseState;
  figure: string;
  caption: string;
  detail?: string;
  loading: boolean;
  error: Error | null;
  retry: () => void;
}

const DOT: Record<PhaseState, string> = {
  done: "bg-confirmed border-confirmed",
  active: "bg-amber border-amber",
  waiting: "bg-card border-input",
};

const STATE_TEXT: Record<PhaseState, string> = {
  done: "Done",
  active: "In progress",
  waiting: "Not started",
};

function arrivalCounts(leaders: Leader[]) {
  const by = (s: string) => leaders.filter((l) => l.status === s).length;
  return {
    total: leaders.length,
    confirmed: by("CONFIRMED"),
    delayed: by("DELAYED"),
    escalated: by("ESCALATED"),
    waiting: by("PENDING") + by("CALLING") + by("NO_ANSWER"),
  };
}

function usePhases(): Phase[] {
  const summary = useSummary();
  const rooms = useRooms();
  const leaders = useLeaders();
  const judging = useJudgingProgress();

  const people = summary.data?.participants ?? 0;
  const actions = summary.data?.action_items.length ?? 0;
  const housed = rooms.data?.rooms.reduce((n, r) => n + r.occupants.length, 0) ?? 0;
  const a = arrivalCounts(leaders.data ?? []);
  const j = judging.data ?? { expected: 0, submitted: 0 };

  return [
    {
      name: "Registration",
      to: "/registrations",
      state: people === 0 ? "waiting" : actions > 0 ? "active" : "done",
      figure: String(people),
      caption: `participants in ${plural(summary.data?.teams ?? 0, "team")}`,
      detail: actions ? `${plural(actions, "action item")} to fix` : undefined,
      loading: summary.isPending,
      error: summary.error,
      retry: () => void summary.refetch(),
    },
    {
      name: "Rooms",
      to: "/logistics",
      state: !rooms.data?.approved ? "waiting" : rooms.data.unassigned.length ? "active" : "done",
      figure: rooms.data?.approved ? `${housed}/${rooms.data.guests}` : "–",
      caption: rooms.data?.approved ? "guests have a bed" : "No room plan approved yet",
      detail: rooms.data?.unassigned.length ? `${plural(rooms.data.unassigned.length, "person", "people")} without a bed` : undefined,
      loading: rooms.isPending,
      error: rooms.error,
      retry: () => void rooms.refetch(),
    },
    {
      name: "Arrivals",
      to: "/arrivals",
      state: a.total === 0 || a.confirmed + a.delayed + a.escalated === 0 ? "waiting" : a.waiting + a.delayed + a.escalated ? "active" : "done",
      figure: a.total ? `${a.confirmed}/${a.total}` : "–",
      caption: a.total ? "team leaders confirmed" : "No team leaders synced yet",
      detail: a.delayed + a.escalated ? `${a.delayed} delayed, ${a.escalated} escalated` : undefined,
      loading: leaders.isPending,
      error: leaders.error,
      retry: () => void leaders.refetch(),
    },
    {
      name: "Judging",
      to: "/judging",
      state: j.expected === 0 ? "waiting" : j.submitted < j.expected ? "active" : "done",
      figure: j.expected ? `${j.submitted}/${j.expected}` : "–",
      caption: j.expected ? "scores in" : "Panels not planned yet",
      loading: judging.isPending,
      error: judging.error,
      retry: () => void judging.refetch(),
    },
  ];
}

function PhaseTrack({ phases }: { phases: Phase[] }) {
  return (
    <ol className="relative grid grid-cols-2 gap-x-4 gap-y-6 rounded-lg border bg-card p-4 sm:p-5 lg:grid-cols-4 lg:gap-0 lg:p-0">
      {phases.map((p, i) => (
        <li key={p.name} className={cn("relative min-w-0 lg:px-6 lg:py-6", i > 0 && "lg:border-l")}>
          <div className="flex items-center gap-2 text-sm">
            <span className={cn("size-2.5 rounded-full border-2", DOT[p.state])} aria-hidden />
            <Link to={p.to} className="font-medium hover:underline">
              {p.name}
            </Link>
            <span className="text-xs text-muted-foreground">{STATE_TEXT[p.state]}</span>
          </div>
          {p.loading ? (
            <Loading rows={1} className="mt-3" />
          ) : p.error ? (
            <div className="mt-3 space-y-2 text-sm">
              <p className="text-escalated">{p.error.message}</p>
              <Button size="sm" variant="outline" onClick={p.retry}>
                Try again
              </Button>
            </div>
          ) : (
            <>
              <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums sm:mt-3 sm:text-3xl">{p.figure}</p>
              <p className="text-sm text-muted-foreground">{p.caption}</p>
              {p.detail && <p className="mt-1 text-sm font-medium text-[#7a5300]">{p.detail}</p>}
            </>
          )}
        </li>
      ))}
    </ol>
  );
}

function Pending() {
  const pending = useProposals("PENDING");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Waiting for you</CardTitle>
        <Button asChild variant="outline" size="sm">
          <Link to="/approvals">Open approvals</Link>
        </Button>
      </CardHeader>
      <CardContent>
        {pending.isPending ? (
          <Loading rows={3} />
        ) : pending.error ? (
          <ErrorState error={pending.error} onRetry={() => void pending.refetch()} />
        ) : pending.data.length === 0 ? (
          <p className="py-6 text-sm text-muted-foreground">Nothing to approve right now.</p>
        ) : (
          <ul className="divide-y">
            {pending.data.slice(0, 6).map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{p.title}</p>
                  <p className="text-xs text-muted-foreground">
                    {kindLabel(p.kind)}, proposed {formatDateTime(p.created_at)}
                  </p>
                </div>
                <StatusBadge status={p.status} />
              </li>
            ))}
            {pending.data.length > 6 && (
              <li className="pt-2.5 text-sm text-muted-foreground">and {pending.data.length - 6} more</li>
            )}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function Activity() {
  const audit = useAuditLog();
  const recent: AuditEntry[] = [...(audit.data ?? [])].reverse().slice(0, 8);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Recent activity</CardTitle>
        <Button asChild variant="outline" size="sm">
          <Link to="/audit">Audit log</Link>
        </Button>
      </CardHeader>
      <CardContent>
        {audit.isPending ? (
          <Loading rows={3} />
        ) : audit.error ? (
          <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />
        ) : recent.length === 0 ? (
          <p className="text-sm text-muted-foreground">No decisions yet. Approved and rejected proposals show up here.</p>
        ) : (
          <ol className="space-y-3">
            {recent.map((e) => (
              <li key={`${e.proposal_id}-${e.at}`} className="flex gap-3 text-sm">
                <time className="w-24 shrink-0 text-xs text-muted-foreground" dateTime={e.at}>
                  {formatDateTime(e.at)}
                </time>
                <div className="min-w-0">
                  <p className="truncate">
                    <span className="font-medium">{e.title}</span>
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    <StatusBadge status={e.outcome} /> by {e.actor || "system"}
                    {e.detail && <> – {e.detail}</>}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

export function OverviewPage() {
  const phases = usePhases();
  return (
    <>
      <PageHeader title="Overview" description="Where the event stands right now." />
      <PhaseTrack phases={phases} />
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Pending />
        <Activity />
      </div>
    </>
  );
}
