import {
  ArrowRight,
  BedDouble,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  ClipboardCheck,
  Gavel,
  Megaphone,
  ShieldCheck,
  TrainFront,
  UserPlus,
  Users,
  UsersRound,
} from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { Link } from "react-router";
import {
  type Proposal,
  useAuditLog,
  useJudgingProgress,
  useLeaders,
  usePanels,
  usePickups,
  usePosts,
  useProposals,
  useRooms,
  useSettings,
  useSummary,
  useTeams,
} from "@/api/queries";
import { useSession } from "@/api/session";
import { Meter, TrendChart } from "@/components/charts";
import { StatCard } from "@/components/kpi";
import { ErrorState, Loading } from "@/components/page";
import { ProposalDialog } from "@/components/proposal-dialog";
import { kindLabel, StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type Agent, type AgentStatus, useAgents } from "@/lib/agents";
import { eventClock, greeting } from "@/lib/event";
import { cn, formatDateTime, formatTime, plural } from "@/lib/utils";

/* ------------------------------------------------------------ Header */

function EventStrip() {
  const settings = useSettings();
  const s = settings.data;
  const clock = eventClock(s?.event_dates);
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-xl border bg-card px-4 py-3">
      <div className="flex min-w-0 items-center gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg border bg-sidebar">
          <CalendarDays className="size-4 text-[#a78bfa]" />
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{s?.event_name ?? "…"}</p>
          <p className="text-xs text-muted-foreground">{s?.event_dates}</p>
        </div>
      </div>
      {clock && (
        <div className="text-sm">
          <p className="text-xs text-muted-foreground">{clock.phase}</p>
          <p className="font-medium tabular-nums">{clock.label}</p>
        </div>
      )}
      <div className="ml-auto flex flex-wrap items-center gap-2">
        <Badge tone={s?.mode === "live" ? "confirmed" : "amber"}>{s?.mode === "live" ? "Live data" : "Demo data"}</Badge>
        {s && (
          <Badge tone={s.auto_approve ? "escalated" : "rail"} title="Who decides before anything is sent">
            <ShieldCheck className="size-3" />
            {s.auto_approve ? "Auto-approve on" : "Every action needs your approval"}
          </Badge>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- KPIs */

function Kpis() {
  const summary = useSummary();
  const teams = useTeams();
  const leaders = useLeaders();
  const rooms = useRooms();
  const pending = useProposals("PENDING");
  const days = summary.data?.registrations_over_time ?? [];
  const last = days.at(-1);
  const beds = (summary.data?.accommodation ?? []).reduce((n, r) => n + r.needs_accommodation, 0);
  const housed = rooms.data?.approved ? rooms.data.rooms.reduce((n, r) => n + r.occupants.length, 0) : null;
  const complete = teams.data?.filter((t) => t.issues.length === 0).length ?? 0;
  const ls = leaders.data ?? [];
  const confirmed = ls.filter((l) => l.status === "CONFIRMED").length;
  const waiting = pending.data?.length ?? 0;

  if (summary.error) return <ErrorState error={summary.error} onRetry={() => void summary.refetch()} />;
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
      <StatCard
        label="Total registrations"
        value={summary.data?.participants ?? 0}
        icon={Users}
        loading={summary.isPending}
        trend={days.length > 1 ? days.map((d) => d.cumulative) : undefined}
        hint={last ? `+${last.count} on ${formatDateTime(last.date).split(",")[0]}` : "No sign-ups yet"}
        to="/registrations"
      />
      <StatCard
        label="Confirmed teams"
        value={teams.data ? `${complete}/${teams.data.length}` : "–"}
        icon={UsersRound}
        loading={teams.isPending}
        hint={summary.data?.action_items.length ? `${plural(summary.data.action_items.length, "action item")} to fix` : "all teams complete"}
        to="/teams"
      />
      <StatCard
        label="Accommodation required"
        value={beds}
        icon={BedDouble}
        loading={summary.isPending}
        hint={housed === null ? "No room plan approved yet" : `${housed} housed so far`}
        to="/accommodation"
      />
      <StatCard
        label="Arrival confirmations"
        value={ls.length ? `${confirmed}/${ls.length}` : "–"}
        icon={TrainFront}
        loading={leaders.isPending}
        tone={ls.some((l) => l.status === "ESCALATED") ? "error" : undefined}
        hint={ls.length ? `${ls.filter((l) => l.status === "DELAYED").length} delayed, ${ls.filter((l) => l.status === "ESCALATED").length} escalated` : "No team leaders synced yet"}
        to="/arrivals"
      />
      <StatCard
        label="Pending approvals"
        value={waiting}
        icon={ClipboardCheck}
        loading={pending.isPending}
        tone={waiting ? "warning" : undefined}
        hint={waiting ? "waiting for your decision" : "nothing waiting"}
        to="/approvals"
      />
    </div>
  );
}

/* --------------------------------------------- A. Registration overview */

function RegistrationOverview() {
  const summary = useSummary();
  const teams = useTeams();
  const [view, setView] = useState<"count" | "cumulative">("count");
  const days = summary.data?.registrations_over_time ?? [];
  const ts = teams.data ?? [];
  const sizes = ts.length ? (ts.reduce((n, t) => n + t.size, 0) / ts.length).toFixed(1) : "–";
  const solo = summary.data ? summary.data.participants - ts.reduce((n, t) => n + t.size, 0) : 0;
  return (
    <Card className="lg:col-span-8">
      <CardHeader className="items-center">
        <div>
          <CardTitle>Registration overview</CardTitle>
          <p className="text-xs text-muted-foreground">Sign-ups per day from the form</p>
        </div>
        <Tabs value={view} onValueChange={(v) => setView(v as typeof view)}>
          <TabsList className="h-8">
            <TabsTrigger value="count" className="text-xs">
              Daily
            </TabsTrigger>
            <TabsTrigger value="cumulative" className="text-xs">
              Total
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </CardHeader>
      <CardContent>
        {summary.isPending ? (
          <Loading rows={5} />
        ) : days.length === 0 ? (
          <p className="py-16 text-center text-sm text-muted-foreground">The chart starts with the first sign-up.</p>
        ) : (
          <TrendChart
            data={days}
            x="date"
            y={view}
            unit={view === "count" ? "sign-ups" : "in total"}
            height={210}
            formatX={(d) => formatDateTime(d).split(",")[0] ?? d}
          />
        )}
        <dl className="mt-4 grid grid-cols-2 gap-3 border-t pt-4 text-sm sm:grid-cols-4">
          {(
            [
              ["Teams formed", ts.length],
              ["Average size", sizes],
              ["Complete teams", ts.filter((t) => t.issues.length === 0).length],
              ["Not in a team", Math.max(0, solo)],
            ] as const
          ).map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs text-muted-foreground">{k}</dt>
              <dd className="mt-0.5 font-semibold tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

/* --------------------------------------------- B. Operational readiness */

interface Readiness {
  name: string;
  value: number;
  max: number;
  text: string;
  to: string;
}

function OperationalReadiness() {
  const posts = usePosts();
  const summary = useSummary();
  const rooms = useRooms();
  const pickups = usePickups();
  const judging = useJudgingProgress();
  const proposals = useProposals();
  const ps = posts.data ?? [];
  const published = ps.filter((p) => p.status === "PUBLISHED").length;
  const housed = rooms.data?.rooms.reduce((n, r) => n + r.occupants.length, 0) ?? 0;
  const covered = new Set(pickups.data?.trips.flatMap((t) => t.teams.map((x) => x.team_id)) ?? []).size;
  const unserved = pickups.data?.unserved.length ?? 0;
  const certs = (proposals.data ?? []).filter((p) => p.kind === "postevent.certificates");
  const certsDone = certs.some((p) => p.status === "EXECUTED");
  const certsWaiting = certs.some((p) => p.status === "PENDING");
  const j = judging.data;

  const rows: Readiness[] = [
    { name: "Promotion", value: published, max: ps.length, text: ps.length ? `${published}/${ps.length} posts out` : "No campaign yet", to: "/promotion" },
    {
      name: "Registration",
      value: Math.round((summary.data?.data_quality.clean_share ?? 0) * 100),
      max: summary.data?.participants ? 100 : 0,
      text: summary.data?.participants ? `${Math.round(summary.data.data_quality.clean_share * 100)}% clean` : "No sign-ups yet",
      to: "/registrations",
    },
    {
      name: "Accommodation",
      value: housed,
      max: rooms.data?.approved ? rooms.data.guests : 0,
      text: rooms.data?.approved ? `${housed}/${rooms.data.guests} housed` : "Not planned",
      to: "/accommodation",
    },
    {
      name: "Transportation",
      value: covered,
      max: pickups.data?.approved ? covered + unserved : 0,
      text: pickups.data?.approved ? `${covered}/${covered + unserved} teams on a trip` : "Not planned",
      to: "/transportation",
    },
    { name: "Judging", value: j?.submitted ?? 0, max: j?.expected ?? 0, text: j?.expected ? `${j.submitted}/${j.expected} scores` : "Not planned", to: "/judging" },
    {
      name: "Certificates",
      value: certsDone ? 1 : 0,
      max: certs.length ? 1 : 0,
      text: certsDone ? "Sent" : certsWaiting ? "Waiting for approval" : "After the event",
      to: "/certificates",
    },
  ];
  return (
    <Card className="lg:col-span-4">
      <CardHeader>
        <div>
          <CardTitle>Operational readiness</CardTitle>
          <p className="text-xs text-muted-foreground">Each phase, from live data</p>
        </div>
      </CardHeader>
      <CardContent>
        <ul className="space-y-4">
          {rows.map((r) => {
            const share = r.max ? r.value / r.max : 0;
            return (
              <li key={r.name}>
                <Link to={r.to} className="group block">
                  <div className="mb-1.5 flex items-baseline justify-between gap-2 text-[13px]">
                    <span className="group-hover:text-[#c4b5fd]">{r.name}</span>
                    <span className="text-xs text-muted-foreground tabular-nums">{r.text}</span>
                  </div>
                  <Meter value={r.value} max={r.max || 1} tone={share >= 1 ? "success" : "violet"} label={`${r.name}: ${r.text}`} />
                </Link>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

/* ------------------------------------------------ D. AI operations panel */

export const STATUS_TONE: Record<AgentStatus, "confirmed" | "amber" | "escalated" | "neutral" | "cyan"> = {
  Running: "cyan",
  "Waiting for approval": "amber",
  "Needs attention": "escalated",
  Idle: "neutral",
  "Not started": "neutral",
};

export function AgentStatusDot({ status }: { status: AgentStatus }) {
  const color = {
    Running: "bg-cyan",
    "Waiting for approval": "bg-amber",
    "Needs attention": "bg-escalated",
    Idle: "bg-[#56627d]",
    "Not started": "bg-[#323d55]",
  }[status];
  return (
    <span className="relative flex size-2 shrink-0" aria-hidden>
      {status === "Running" && <span className={cn("absolute inset-0 animate-ping rounded-full opacity-60", color)} />}
      <span className={cn("relative size-2 rounded-full", color)} />
    </span>
  );
}

function AgentRow({ a }: { a: Agent }) {
  const Icon = a.icon;
  return (
    <li className="flex items-center gap-3 py-2.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg border bg-sidebar">
        <Icon className="size-4 text-cyan" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-2 text-[13px] font-medium">
          <AgentStatusDot status={a.status} />
          <span className="truncate">{a.name}</span>
        </p>
        <p className="truncate text-xs text-muted-foreground">{a.task}</p>
      </div>
      <div className="hidden shrink-0 text-right sm:block">
        <Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge>
        <p className="mt-0.5 text-[11px] text-muted-foreground">{a.lastRun ? formatDateTime(a.lastRun) : "never run"}</p>
      </div>
      <Button asChild variant="ghost" size="icon" className="size-7 shrink-0">
        <Link to={`/agents#${a.id}`} aria-label={`View ${a.name}`}>
          <ArrowRight />
        </Link>
      </Button>
    </li>
  );
}

function AiOperations() {
  const { agents, isPending } = useAgents();
  const running = agents.filter((a) => a.status === "Running").length;
  const attention = agents.filter((a) => a.status === "Needs attention" || a.status === "Waiting for approval").length;
  return (
    <Card className="lg:col-span-7">
      <CardHeader>
        <div>
          <CardTitle>AI operations</CardTitle>
          <p className="text-xs text-muted-foreground">
            {running} running, {attention} need you. Agents propose; you approve.
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link to="/agents">Open agents</Link>
        </Button>
      </CardHeader>
      <CardContent>
        {isPending ? (
          <Loading rows={5} />
        ) : (
          <ul className="divide-y">
            {agents.map((a) => (
              <AgentRow key={a.id} a={a} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

/* ------------------------------------------------- E. Pending approvals */

function PendingApprovals() {
  const pending = useProposals("PENDING");
  const [open, setOpen] = useState<{ p: Proposal; reject: boolean } | null>(null);
  return (
    <Card className="lg:col-span-5">
      <CardHeader>
        <div>
          <CardTitle>Pending approvals</CardTitle>
          <p className="text-xs text-muted-foreground">Nothing is sent until you approve it</p>
        </div>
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
          <div className="flex flex-col items-center gap-2 py-10 text-center text-sm text-muted-foreground">
            <CheckCircle2 className="size-5 text-confirmed" />
            Nothing to approve right now.
          </div>
        ) : (
          <ul className="divide-y">
            {pending.data.slice(0, 5).map((p) => (
              <li key={p.id} className="py-2.5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium">{p.title}</p>
                    <p className="text-xs text-muted-foreground">
                      {kindLabel(p.kind)}, proposed {formatDateTime(p.created_at)}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <Button size="sm" variant="ghost" onClick={() => setOpen({ p, reject: false })}>
                      Review
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => setOpen({ p, reject: true })}>
                      Reject
                    </Button>
                    <Button size="sm" onClick={() => setOpen({ p, reject: false })}>
                      Approve
                    </Button>
                  </div>
                </div>
              </li>
            ))}
            {pending.data.length > 5 && <li className="pt-2.5 text-xs text-muted-foreground">and {pending.data.length - 5} more in Approvals</li>}
          </ul>
        )}
      </CardContent>
      {open && <ProposalDialog proposal={open.p} startRejecting={open.reject} onClose={() => setOpen(null)} />}
    </Card>
  );
}

/* ----------------------------------------------------- C. Live activity */

const KIND_ICON: Record<string, ReactNode> = {
  promotion: <Megaphone />,
  registration: <UserPlus />,
  logistics: <BedDouble />,
  arrival: <TrainFront />,
  judging: <Gavel />,
  postevent: <CheckCircle2 />,
};

interface FeedItem {
  key: string;
  at: string;
  kind: string;
  title: string;
  detail: ReactNode;
}

function LiveActivity() {
  const audit = useAuditLog();
  const proposals = useProposals();
  const items = useMemo<FeedItem[]>(() => {
    const decided: FeedItem[] = (audit.data ?? []).map((e) => ({
      key: `a-${e.proposal_id}-${e.at}`,
      at: e.at,
      kind: e.kind,
      title: e.title,
      detail: (
        <>
          <StatusBadge status={e.outcome} /> by {e.actor || "system"}
          {e.detail && <span className="text-muted-foreground"> · {e.detail}</span>}
        </>
      ),
    }));
    const proposed: FeedItem[] = (proposals.data ?? []).map((p) => ({
      key: `p-${p.id}`,
      at: p.created_at,
      kind: p.kind,
      title: p.title,
      detail: <span className="text-muted-foreground">{kindLabel(p.kind)} proposed by HackPilot</span>,
    }));
    return [...decided, ...proposed].sort((a, b) => b.at.localeCompare(a.at)).slice(0, 8);
  }, [audit.data, proposals.data]);

  return (
    <Card className="lg:col-span-7">
      <CardHeader>
        <div>
          <CardTitle>Live activity</CardTitle>
          <p className="text-xs text-muted-foreground">Proposals and decisions, newest first</p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link to="/audit">Activity log</Link>
        </Button>
      </CardHeader>
      <CardContent>
        {audit.isPending || proposals.isPending ? (
          <Loading rows={4} />
        ) : audit.error ? (
          <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />
        ) : items.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">No activity yet. Proposals and decisions show up here.</p>
        ) : (
          <ol className="relative space-y-4 before:absolute before:top-2 before:bottom-2 before:left-[15px] before:w-px before:bg-border">
            {items.map((e) => (
              <li key={e.key} className="relative flex gap-3">
                <span className="relative z-10 grid size-8 shrink-0 place-items-center rounded-full border bg-card [&_svg]:size-3.5 [&_svg]:text-muted-foreground">
                  {KIND_ICON[e.kind.split(".")[0] ?? ""] ?? <CheckCircle2 />}
                </span>
                <div className="min-w-0 flex-1 pt-0.5">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="truncate text-[13px] font-medium">{e.title}</p>
                    <time className="shrink-0 text-[11px] text-muted-foreground" dateTime={e.at}>
                      {formatDateTime(e.at)}
                    </time>
                  </div>
                  <p className="mt-0.5 truncate text-xs">{e.detail}</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

/* ------------------------------------------------- F. Upcoming schedule */

interface Upcoming {
  key: string;
  at: Date;
  title: string;
  where: string;
  icon: ReactNode;
}

function UpcomingSchedule() {
  const posts = usePosts();
  const leaders = useLeaders();
  const panels = usePanels();
  const items = useMemo<Upcoming[]>(() => {
    const now = new Date();
    const out: Upcoming[] = [];
    for (const p of posts.data ?? []) {
      if ((p.status === "SCHEDULED" || p.status === "PROPOSED") && p.publish_at)
        out.push({ key: `post-${p.post_id}`, at: new Date(p.publish_at), title: p.title, where: `${p.channel} post`, icon: <Megaphone /> });
    }
    for (const l of leaders.data ?? []) {
      if (l.expected_arrival && l.status !== "CONFIRMED")
        out.push({
          key: `arr-${l.row_id}`,
          at: new Date(l.expected_arrival.replace(" ", "T")),
          title: `${l.group_name} arrives`,
          where: l.station,
          icon: <TrainFront />,
        });
    }
    if (panels.data?.approved)
      for (const room of panels.data.panels)
        for (const s of room.slots)
          out.push({ key: `slot-${room.room}-${s.team_id}`, at: new Date(s.start), title: `${s.team_name} pitches`, where: room.room, icon: <Gavel /> });
    return out
      .filter((i) => !Number.isNaN(i.at.getTime()) && i.at > now)
      .sort((a, b) => a.at.getTime() - b.at.getTime())
      .slice(0, 7);
  }, [posts.data, leaders.data, panels.data]);

  return (
    <Card className="lg:col-span-5">
      <CardHeader>
        <div>
          <CardTitle>Upcoming schedule</CardTitle>
          <p className="text-xs text-muted-foreground">Posts, arrivals and pitches still ahead</p>
        </div>
        <CalendarClock className="size-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        {posts.isPending && leaders.isPending ? (
          <Loading rows={4} />
        ) : items.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">Nothing scheduled ahead.</p>
        ) : (
          <ol className="space-y-1">
            {items.map((i) => (
              <li key={i.key} className="flex items-center gap-3 rounded-md px-1 py-1.5 hover:bg-white/[0.02]">
                <span className="w-16 shrink-0 text-right whitespace-nowrap">
                  <span className="block text-[13px] font-medium tabular-nums">{formatTime(i.at.toISOString())}</span>
                  <span className="block text-[11px] text-muted-foreground">{formatDateTime(i.at.toISOString()).split(",")[0]}</span>
                </span>
                <span className="h-8 w-px bg-border" aria-hidden />
                <span className="text-muted-foreground [&_svg]:size-3.5">{i.icon}</span>
                <span className="min-w-0">
                  <span className="block truncate text-[13px]">{i.title}</span>
                  <span className="block truncate text-xs text-muted-foreground capitalize">{i.where}</span>
                </span>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

/* --------------------------------------------------------------- Page */

export function OverviewPage() {
  const me = useSession().data;
  const first = (me?.name ?? "").split(/\s+/)[0] || "Organizer";
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1>
            {greeting()}, {first}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">Here's what's happening with your hackathon.</p>
        </div>
      </header>
      <EventStrip />
      <Kpis />
      <div className="grid gap-5 lg:grid-cols-12 [&>*]:min-w-0">
        <RegistrationOverview />
        <OperationalReadiness />
        <AiOperations />
        <PendingApprovals />
        <LiveActivity />
        <UpcomingSchedule />
      </div>
    </div>
  );
}
