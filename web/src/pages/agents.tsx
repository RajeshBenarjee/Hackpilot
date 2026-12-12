import { ArrowRight, CheckCircle2, Hand, Play, ScrollText, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router";
import { toast } from "sonner";
import { type Proposal, useIngest, usePlan, usePlanPanels, usePropose, useProposals, useStrategyReview } from "@/api/queries";
import { DataTable } from "@/components/data-table";
import { NotConnected, StatCard, StatGrid } from "@/components/kpi";
import { ErrorState, Loading, PageHeader } from "@/components/page";
import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { NativeSelect } from "@/components/ui/input";
import { type Agent, successRate, useAgents } from "@/lib/agents";
import { cn, formatDateTime, plural } from "@/lib/utils";
import { AgentStatusDot, STATUS_TONE } from "@/pages/overview";

/* ------------------------------------------------------- Manual runs */

interface RunSpec {
  label: string;
  /** What happens, in words, shown before it runs. */
  effect: string;
  run: () => Promise<string>;
}

/** Existing endpoints only. Calls are not here: "Start calls" phones every pending leader. */
function useRunSpecs(): Record<string, RunSpec> {
  const ingest = useIngest();
  const plan = usePlan();
  const panels = usePlanPanels();
  const strategy = useStrategyReview();
  const reminders = usePropose("/postevent/feedback/reminders");
  const proposed = (p: { title: string; status: string } | null) =>
    !p ? "Nothing to propose right now." : p.status === "PENDING" ? `${p.title} is waiting in Approvals.` : `${p.title}: ${p.status.toLowerCase()}.`;
  return {
    registration: {
      label: "Pull new sign-ups",
      effect: "Reads new answers from the Google Form and cleans them. It sends nothing to anyone.",
      run: async () => {
        const r = await ingest.mutateAsync(undefined);
        return `${plural(r.received, "row")} read, ${r.new} new.`;
      },
    },
    accommodation: {
      label: "Plan rooms",
      effect: "Proposes a room allocation. Nothing is saved or emailed until you approve it.",
      run: async () => proposed(await plan.mutateAsync("rooms")),
    },
    transportation: {
      label: "Plan pickups",
      effect: "Proposes station pickups. Nothing is saved or sent until you approve it.",
      run: async () => proposed(await plan.mutateAsync("pickups")),
    },
    judging: {
      label: "Plan panels",
      effect: "Proposes judging panels and slots. Score links are emailed only after you approve.",
      run: async () => proposed(await panels.mutateAsync()),
    },
    promotion: {
      label: "Review channels",
      effect: "Compares sign-ups per channel and proposes changes to upcoming posts, for your approval.",
      run: async () => {
        const r = await strategy.mutateAsync();
        return r.adjustments.length ? `${plural(r.adjustments.length, "change")} proposed for approval.` : "No changes suggested.";
      },
    },
    feedback: {
      label: "Propose reminders",
      effect: "Proposes reminder emails to people who have not given feedback. Nothing is sent until you approve.",
      run: async () => proposed(await reminders.mutateAsync()),
    },
  };
}

function RunDialog({ agent, spec, onClose }: { agent: Agent; spec: RunSpec; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try {
      toast.success(`${agent.name}: ${await spec.run()}`);
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "The run failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>
            {spec.label}: {agent.name}
          </DialogTitle>
          <DialogDescription>{spec.effect}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => void go()} disabled={busy}>
            <Play /> {busy ? "Running…" : spec.label}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------ Cards */

function AgentCard({ a, spec, onRun, highlight }: { a: Agent; spec?: RunSpec; onRun: () => void; highlight: boolean }) {
  const Icon = a.icon;
  const rate = successRate(a);
  return (
    <Card id={a.id} className={cn("flex scroll-mt-20 flex-col p-5 transition-colors", highlight && "border-violet/60")}>
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-lg border bg-sidebar">
          <Icon className="size-5 text-cyan" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold">{a.name}</h2>
            <Badge tone={STATUS_TONE[a.status]}>
              <AgentStatusDot status={a.status} />
              {a.status}
            </Badge>
          </div>
          <p className="mt-1 text-[13px] text-muted-foreground">{a.purpose}</p>
        </div>
      </div>

      <div className="mt-4 rounded-lg border bg-sidebar px-3 py-2.5 text-[13px]">
        <p className="text-xs text-muted-foreground">Current task</p>
        <p className="mt-0.5">{a.task}</p>
      </div>

      <dl className="mt-4 grid grid-cols-3 gap-3 text-[13px]">
        <div>
          <dt className="text-xs text-muted-foreground">Last run</dt>
          <dd className="mt-0.5 tabular-nums">{a.lastRun ? formatDateTime(a.lastRun) : "Never"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Runs</dt>
          <dd className="mt-0.5 tabular-nums">{a.runs}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Success rate</dt>
          <dd className="mt-0.5 tabular-nums">{rate === null ? "–" : `${Math.round(rate * 100)}%`}</dd>
        </div>
      </dl>
      {a.engine && <p className="mt-3 text-xs text-muted-foreground">Engine: {a.engine}</p>}

      <div className="mt-4 flex-1">
        <p className="mb-1.5 text-xs text-muted-foreground">Recent activity</p>
        {a.history.length === 0 ? (
          <p className="text-[13px] text-muted-foreground">No proposals yet.</p>
        ) : (
          <ul className="space-y-1.5">
            {a.history.slice(0, 3).map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-2 text-[13px]">
                <span className="truncate">{p.title}</span>
                <StatusBadge status={p.status} />
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-2 border-t pt-4">
        {spec && (
          <Button size="sm" onClick={onRun}>
            <Play /> {spec.label}
          </Button>
        )}
        <Button size="sm" variant="outline" asChild>
          <Link to={a.to}>
            Open work <ArrowRight />
          </Link>
        </Button>
        <Button size="sm" variant="ghost" asChild>
          <Link to="/audit">
            <ScrollText /> Logs
          </Link>
        </Button>
      </div>
    </Card>
  );
}

/* ---------------------------------------------------------- Console */

interface ConsoleRow {
  p: Proposal;
  agent: string;
}

function ActivityConsole({ agents }: { agents: Agent[] }) {
  const [agent, setAgent] = useState("");
  const [status, setStatus] = useState("");
  const rows = useMemo<ConsoleRow[]>(
    () =>
      agents
        .flatMap((a) => a.history.map((p) => ({ p, agent: a.name })))
        .filter((r) => (!agent || r.agent === agent) && (!status || r.p.status === status)),
    [agents, agent, status],
  );
  return (
    <DataTable
      rows={rows}
      rowKey={(r) => r.p.id}
      searchPlaceholder="Search tasks"
      initialSort={{ key: "at", desc: true }}
      empty="No agent runs match."
      exportName="agent-activity"
      toolbar={
        <>
          <NativeSelect aria-label="Agent" value={agent} onChange={(e) => setAgent(e.target.value)} className="w-auto">
            <option value="">All agents</option>
            {agents.map((a) => (
              <option key={a.id}>{a.name}</option>
            ))}
          </NativeSelect>
          <NativeSelect aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="w-auto">
            <option value="">Any status</option>
            <option value="PENDING">Waiting for approval</option>
            <option value="EXECUTED">Done</option>
            <option value="FAILED">Failed</option>
            <option value="REJECTED">Rejected</option>
          </NativeSelect>
        </>
      }
      columns={[
        { key: "at", header: "Time", value: (r) => r.p.created_at, cell: (r) => <span className="text-muted-foreground tabular-nums">{formatDateTime(r.p.created_at)}</span> },
        { key: "agent", header: "Agent", className: "hidden md:table-cell" },
        {
          key: "task",
          header: "Task",
          value: (r) => r.p.title,
          cell: (r) => (
            <div className="min-w-0">
              <p className="font-medium">{r.p.title}</p>
              {r.p.error ? <p className="text-xs text-[#f87171]">{r.p.error}</p> : r.p.result ? <p className="text-xs text-muted-foreground">{r.p.result}</p> : null}
            </div>
          ),
        },
        { key: "status", header: "Status", value: (r) => r.p.status, cell: (r) => <StatusBadge status={r.p.status} /> },
        {
          key: "human",
          header: "Human step",
          className: "hidden sm:table-cell",
          value: (r) => r.p.decided_by,
          cell: (r) =>
            r.p.status === "PENDING" ? (
              <Link to="/approvals" className="inline-flex items-center gap-1 text-[#fbbf24] hover:underline">
                <Hand className="size-3.5" /> Your approval
              </Link>
            ) : r.p.decided_by ? (
              <span className="text-muted-foreground">by {r.p.decided_by}</span>
            ) : (
              <span className="text-muted-foreground">–</span>
            ),
        },
      ]}
    />
  );
}

/* ------------------------------------------------------------- Page */

export function AgentsPage() {
  const { agents, isPending, error } = useAgents();
  const specs = useRunSpecs();
  const proposals = useProposals();
  const [running, setRunning] = useState<Agent | null>(null);
  const { hash } = useLocation();
  const target = hash.slice(1);

  useEffect(() => {
    if (target && !isPending) document.getElementById(target)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [target, isPending]);

  const all = proposals.data ?? [];
  const done = all.filter((p) => p.status === "EXECUTED").length;
  const failed = all.filter((p) => p.status === "FAILED").length;
  const count = (s: Agent["status"]) => agents.filter((a) => a.status === s).length;

  return (
    <>
      <PageHeader
        title="AI agents"
        description="Seven agents run the event's routine work. Each one proposes; anything that reaches real people waits for your approval."
        actions={
          <Button variant="outline" asChild>
            <Link to="/workflows">
              <Sparkles /> See the workflow
            </Link>
          </Button>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void proposals.refetch()} />
      ) : isPending ? (
        <Loading rows={8} />
      ) : (
        <>
          <StatGrid className="mb-6">
            <StatCard label="Running" value={count("Running")} icon={Play} hint="working right now" />
            <StatCard label="Waiting for approval" value={count("Waiting for approval")} icon={Hand} tone={count("Waiting for approval") ? "warning" : undefined} to="/approvals" />
            <StatCard label="Need attention" value={count("Needs attention")} icon={XCircle} tone={count("Needs attention") ? "error" : undefined} hint="failed or escalated" />
            <StatCard label="Actions completed" value={done} icon={CheckCircle2} tone="success" hint={`${failed} failed`} />
            <StatCard label="Approval rate" value={all.length ? `${Math.round((all.filter((p) => p.status !== "REJECTED").length / all.length) * 100)}%` : "–"} icon={ShieldCheck} hint="of proposals not rejected" />
          </StatGrid>

          <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
            {agents.map((a) => (
              <AgentCard key={a.id} a={a} spec={specs[a.id]} onRun={() => setRunning(a)} highlight={a.id === target} />
            ))}
          </div>

          <NotConnected className="mt-4">
            Pausing or switching off an agent, and changing its settings here, need backend support. Today an agent acts only when you, or
            its timer in .env, start it, and every outward action waits in Approvals.
          </NotConnected>

          <section className="mt-8">
            <h2 className="mb-1">Activity console</h2>
            <p className="mb-3 text-sm text-muted-foreground">Every task the agents proposed, its result, and the human step it needed.</p>
            <ActivityConsole agents={agents} />
          </section>
        </>
      )}
      {running && specs[running.id] && <RunDialog agent={running} spec={specs[running.id] as RunSpec} onClose={() => setRunning(null)} />}
    </>
  );
}

/* --------------------------------------------------------- Workflow */

interface Step {
  agent: string;
  trigger: string;
  gate: string;
  effect: string;
  gated: boolean;
}

const STAGES: { name: string; steps: Step[] }[] = [
  {
    name: "Before the event",
    steps: [
      { agent: "promotion", trigger: "You create a promotion plan", gate: "You approve each post", effect: "Post goes out on its channel", gated: true },
      { agent: "registration", trigger: "A Google Form answer arrives (timer or Pull)", gate: "No approval needed: it only cleans data", effect: "Participants, Teams and Leaders tabs updated", gated: false },
      { agent: "accommodation", trigger: "You click Plan rooms", gate: "You approve the room plan", effect: "Rooms saved and each guest emailed", gated: true },
    ],
  },
  {
    name: "Event days",
    steps: [
      { agent: "transportation", trigger: "You click Plan pickups, or a call reports a delay", gate: "You approve the plan or re-plan", effect: "Trips saved and teams told their pickup", gated: true },
      { agent: "voice", trigger: "You start calls (all, or one row)", gate: "Calls happen only when you start them", effect: "Board updated; problems escalated on Telegram", gated: true },
      { agent: "judging", trigger: "You click Plan panels", gate: "You approve panels, then results", effect: "Score links emailed; leaderboard released", gated: true },
    ],
  },
  {
    name: "After the event",
    steps: [{ agent: "feedback", trigger: "Feedback form answers arrive", gate: "You approve reminders and certificates", effect: "Emails and certificates sent", gated: true }],
  },
];

function FlowBox({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("flex min-h-16 items-center rounded-lg border bg-card px-3 py-2.5 text-[13px]", className)}>{children}</div>;
}

function Arrow() {
  return (
    <span className="flex items-center justify-center text-[#3a4766]" aria-hidden>
      <ArrowRight className="size-4 rotate-90 md:rotate-0" />
    </span>
  );
}

export function WorkflowsPage() {
  const { agents } = useAgents();
  const byId = new Map(agents.map((a) => [a.id, a]));
  return (
    <>
      <PageHeader
        title="Workflows"
        description="How the agents connect across the hackathon lifecycle, and where you stay in control."
      />
      <div className="mb-5 flex flex-wrap gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm border border-cyan/50 bg-cyan/10" /> AI agent (live status)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm border border-amber/50 bg-amber/10" /> Human approval gate
        </span>
      </div>
      <div className="space-y-8">
        {STAGES.map((stage) => (
          <section key={stage.name}>
            <h2 className="mb-3 text-sm text-muted-foreground">{stage.name}</h2>
            <div className="space-y-3">
              {stage.steps.map((s) => {
                const a = byId.get(s.agent);
                const Icon = a?.icon;
                return (
                  <div key={s.agent} className="grid items-stretch gap-2 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1.1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)]">
                    <FlowBox className="text-muted-foreground">{s.trigger}</FlowBox>
                    <Arrow />
                    <Link to={`/agents#${s.agent}`} className="block">
                      <FlowBox className="h-full gap-2.5 border-cyan/30 bg-cyan/[0.04] hover:border-cyan/60">
                        {Icon && <Icon className="size-4 shrink-0 text-cyan" />}
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium">{a?.name}</span>
                          <span className="block truncate text-xs text-muted-foreground">{a?.task}</span>
                        </span>
                        {a && <AgentStatusDot status={a.status} />}
                      </FlowBox>
                    </Link>
                    <Arrow />
                    <FlowBox className={cn("gap-2", s.gated ? "border-amber/30 bg-amber/[0.04]" : "border-dashed")}>
                      {s.gated ? <ShieldCheck className="size-4 shrink-0 text-amber" /> : <CheckCircle2 className="size-4 shrink-0 text-muted-foreground" />}
                      {s.gate}
                    </FlowBox>
                    <Arrow />
                    <FlowBox>{s.effect}</FlowBox>
                  </div>
                );
              })}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
