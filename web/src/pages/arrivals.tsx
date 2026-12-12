import { AlertOctagon, Bot, CheckCircle2, Clock, Phone, PhoneCall, PhoneMissed, Send, TrainFront } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import { useLive } from "@/api/live";
import {
  type Campaign,
  type Leader,
  useCallOne,
  useLeaders,
  useProposeInvites,
  useSettings,
  useStartCalls,
  useUnregistered,
} from "@/api/queries";
import { useSession } from "@/api/session";
import { StatCard } from "@/components/kpi";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input, NativeSelect } from "@/components/ui/input";
import { cn, plural } from "@/lib/utils";

/** Board order: what needs a person first. */
const STATUSES = ["ESCALATED", "DELAYED", "NO_ANSWER", "CALLING", "PENDING", "CONFIRMED"] as const;

const BOARD: Record<string, { label: string; className: string }> = {
  ESCALATED: { label: "Escalated", className: "text-[#FF9A8F]" },
  DELAYED: { label: "Delayed", className: "text-amber" },
  NO_ANSWER: { label: "No answer", className: "text-white/80" },
  CALLING: { label: "Calling", className: "text-cyan" },
  PENDING: { label: "Not called", className: "text-white/55" },
  CONFIRMED: { label: "On time", className: "text-[#86DDB0]" },
};

function boardStatus(l: Leader): string {
  const meta = BOARD[l.status];
  if (!meta) return l.status;
  if (l.status === "DELAYED" && l.delay_minutes) return `Delayed ${l.delay_minutes} min`;
  if (l.status === "NO_ANSWER" && l.attempts) return `No answer (${plural(l.attempts, "try", "tries")})`;
  return meta.label;
}

/** "2026-12-20 11:20" or an ISO time: the clock time and the day, split for the board. */
function splitTime(value: string | null | undefined): { time: string; day: string } {
  if (!value) return { time: "–", day: "" };
  const m = /(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/.exec(value);
  if (!m?.[1] || !m[2]) return { time: value, day: "" };
  const day = new Date(`${m[1]}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  return { time: m[2], day };
}

/** The reported new arrival time, when the leader gave one (the API may also say "on time"). */
function newTime(l: Leader): string | null {
  if (l.status === "CONFIRMED") return null;
  const m = /(\d{1,2}):(\d{2})/.exec(l.eta ?? "") ?? (l.delay_minutes ? /(\d{2}):(\d{2})/.exec(l.expected_arrival) : null);
  if (!m?.[1] || !m[2]) return null;
  const minutes = Number(m[1]) * 60 + Number(m[2]) + (l.eta && /\d:\d/.test(l.eta) ? 0 : (l.delay_minutes ?? 0));
  const h = Math.floor(minutes / 60) % 24;
  return `${String(h).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

/** Row ids whose status changed since the previous data, for one amber flash. */
function useChanged(leaders: Leader[] | undefined): Set<string> {
  const previous = useRef<Map<string, string> | null>(null);
  const [changed, setChanged] = useState<Set<string>>(new Set());
  useEffect(() => {
    if (!leaders) return;
    const now = new Map(leaders.map((l) => [l.row_id, l.status]));
    const before = previous.current;
    previous.current = now;
    if (!before) return;
    const moved = new Set([...now].filter(([id, s]) => before.has(id) && before.get(id) !== s).map(([id]) => id));
    if (moved.size === 0) return;
    setChanged(moved);
    const timer = setTimeout(() => setChanged(new Set()), 2500);
    return () => clearTimeout(timer);
  }, [leaders]);
  return changed;
}

function campaignMessage(r: Campaign): string {
  const parts = [`${r.started.length} started`];
  if (r.skipped.length) parts.push(`${r.skipped.length} skipped`);
  if (r.failed.length) parts.push(`${r.failed.length} failed`);
  return `Calls: ${parts.join(", ")}.`;
}

function Board({ leaders, canCall }: { leaders: Leader[]; canCall: (l: Leader) => boolean }) {
  const changed = useChanged(leaders);
  const call = useCallOne();
  const ring = (l: Leader) =>
    call.mutate(l.row_id, {
      onSuccess: (r) => {
        const why = r.skip_reasons[l.row_id];
        if (r.started.length) toast.success(`Calling ${l.name} (${l.group_name}).`);
        else toast.warning(`${l.name} was not called${why ? `: ${why}` : "."}`);
      },
      onError: (e) => toast.error(e.message),
    });

  return (
    <div className="overflow-hidden rounded-xl border bg-card text-foreground">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Team leaders by expected arrival</caption>
        <thead className="border-b bg-sidebar/60 text-xs text-white/55">
          <tr>
            <th scope="col" className="px-4 py-3 font-medium">Due</th>
            <th scope="col" className="px-4 py-3 font-medium">Team</th>
            <th scope="col" className="hidden px-4 py-3 font-medium md:table-cell">From</th>
            <th scope="col" className="px-4 py-3 font-medium">Status</th>
            <th scope="col" className="hidden px-4 py-3 font-medium whitespace-nowrap lg:table-cell">New time</th>
            <th scope="col" className="hidden px-4 py-3 font-medium sm:table-cell">Bot</th>
            <th scope="col" className="px-4 py-3"><span className="sr-only">Call</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#1c2539]">
          {leaders.map((l) => {
            const due = splitTime(l.expected_arrival);
            const eta = newTime(l);
            return (
              <tr key={l.row_id} className={cn("group align-top", changed.has(l.row_id) && "board-flash")} data-status={l.status}>
                <td className="px-4 py-3">
                  <p className="text-xl font-semibold tabular-nums tracking-tight">{due.time}</p>
                  <p className="text-xs text-white/55">{due.day}</p>
                </td>
                <td className="px-4 py-3">
                  <p className="font-semibold">{l.group_name}</p>
                  <p className="text-white/70">{l.name}</p>
                  <p className="text-xs text-white/55 md:hidden">{l.station}</p>
                </td>
                <td className="hidden px-4 py-3 md:table-cell">
                  <p>{l.station}</p>
                  <p className="text-xs text-white/55 capitalize">{l.mode}</p>
                </td>
                <td className="px-4 py-3">
                  <p className={cn("font-semibold whitespace-nowrap", BOARD[l.status]?.className, l.status === "CALLING" && "motion-safe:animate-pulse")}>
                    {boardStatus(l)}
                  </p>
                  {l.status === "ESCALATED" && l.notes && <p className="mt-0.5 max-w-xs text-xs text-white/70">{l.notes}</p>}
                  {eta && <p className="text-xs text-white/55 lg:hidden">Now due {eta}</p>}
                </td>
                <td className="hidden px-4 py-3 tabular-nums lg:table-cell">{eta ?? <span className="text-white/40">–</span>}</td>
                <td className="hidden px-4 py-3 sm:table-cell">
                  {l.registered_with_bot ? <span className="text-white/60">Joined</span> : <span className="text-[#F2C46B]">Not yet</span>}
                </td>
                <td className="px-4 py-2 text-right">
                  {canCall(l) && l.status !== "CONFIRMED" && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="border-violet/40 bg-violet/15 text-[#ddd6fe] hover:bg-violet/30 hover:text-white md:opacity-0 md:transition-opacity md:group-focus-within:opacity-100 md:group-hover:opacity-100"
                      disabled={l.status === "CALLING" || (call.isPending && call.variables === l.row_id)}
                      onClick={() => ring(l)}
                      aria-label={`Call ${l.name}`}
                    >
                      <Phone /> <span className="hidden xl:inline">Call</span>
                    </Button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function StartCallsDialog({ waiting, onClose }: { waiting: number; onClose: () => void }) {
  const start = useStartCalls();
  const settings = useSettings();
  const channel = settings.data?.call_channel === "phone" ? "a phone call" : "a Telegram talk link";
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Start arrival calls</DialogTitle>
          <DialogDescription>
            Every leader who has not confirmed yet gets {channel}. {plural(waiting, "leader")} {waiting === 1 ? "is" : "are"} waiting.
            Answers update the board as they come in.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={start.isPending}
            onClick={() =>
              start.mutate(undefined, {
                onSuccess: (r) => {
                  toast.success(campaignMessage(r));
                  onClose();
                },
                onError: (e) => toast.error(e.message),
              })
            }
          >
            <PhoneCall /> {start.isPending ? "Starting…" : "Start calls"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function InviteDialog({ onClose }: { onClose: () => void }) {
  const missing = useUnregistered(true);
  const propose = useProposeInvites();
  const rows = missing.data ?? [];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Invite leaders to the bot</DialogTitle>
          <DialogDescription>
            Leaders who have not joined the Telegram bot cannot get talk links. The invite goes out after you approve it.
          </DialogDescription>
        </DialogHeader>
        {missing.isPending ? (
          <Loading rows={3} />
        ) : missing.error ? (
          <ErrorState error={missing.error} onRetry={() => void missing.refetch()} />
        ) : rows.length === 0 ? (
          <p className="text-sm">Every leader has joined the bot.</p>
        ) : (
          <ul className="max-h-[45vh] divide-y overflow-y-auto rounded-md border text-sm">
            {rows.map((r) => (
              <li key={r.row_id} className="flex justify-between gap-2 px-3 py-2">
                <span>
                  {r.name} <span className="text-muted-foreground">({r.group_name})</span>
                </span>
                <span className="text-muted-foreground">{r.coordinator}</span>
              </li>
            ))}
          </ul>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!rows.length || propose.isPending}
            onClick={() =>
              propose.mutate(undefined, {
                onSuccess: (p) => {
                  if (!p) toast.info("Everyone has already joined the bot.");
                  else if (p.status === "PENDING") toast.success("Invite is waiting in Approvals.");
                  else toast.success(p.result || "Invites sent.");
                  onClose();
                },
                onError: (e) => toast.error(e.message),
              })
            }
          >
            <Send /> Invite {plural(rows.length, "leader")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ArrivalsPage() {
  const me = useSession().data;
  const isAdmin = me?.role === "admin";
  const leaders = useLeaders();
  const { connected } = useLive();
  const [status, setStatus] = useState<string>("");
  const [station, setStation] = useState("");
  const [query, setQuery] = useState("");
  const [dialog, setDialog] = useState<"calls" | "invite" | null>(null);

  const all = useMemo(
    () => [...(leaders.data ?? [])].sort((a, b) => a.expected_arrival.localeCompare(b.expected_arrival)),
    [leaders.data],
  );
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const l of all) c[l.status] = (c[l.status] ?? 0) + 1;
    return c;
  }, [all]);
  const stations = useMemo(() => [...new Set(all.map((l) => l.station))].sort(), [all]);
  const needle = query.trim().toLowerCase();
  const shown = all.filter(
    (l) =>
      (!status || l.status === status) &&
      (!station || l.station === station) &&
      (!needle || `${l.name} ${l.group_name}`.toLowerCase().includes(needle)),
  );
  const waiting = all.length - (counts.CONFIRMED ?? 0);
  const notJoined = all.filter((l) => !l.registered_with_bot).length;

  const description = isAdmin
    ? "Team leaders by arrival time. A call confirms each team's train or bus."
    : `Leaders arriving at ${me?.station || "your station"}. Call anyone who has not confirmed.`;

  return (
    <>
      <PageHeader
        title={isAdmin ? "Arrival tracking" : "Arrivals"}
        description={description}
        actions={
          isAdmin && (
            <>
              <Button variant="outline" onClick={() => setDialog("invite")} disabled={!all.length}>
                <Send /> Invite to bot{notJoined ? ` (${notJoined})` : ""}
              </Button>
              <Button onClick={() => setDialog("calls")} disabled={!all.length}>
                <PhoneCall /> Start calls
              </Button>
            </>
          )
        }
      />
      {leaders.error ? (
        <ErrorState error={leaders.error} onRetry={() => void leaders.refetch()} />
      ) : leaders.isPending ? (
        <Loading rows={8} />
      ) : all.length === 0 ? (
        <EmptyState title="No team leaders yet">
          {isAdmin ? (
            <>
              Send team leaders from <Link to="/registrations" className="text-[#c4b5fd] underline">Registrations</Link> to fill the board.
            </>
          ) : (
            "Leaders for your station will appear here once the organizers send them."
          )}
        </EmptyState>
      ) : (
        <>
          <ArrivalStats leaders={all} />
          <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
            <StatusChip label="All" count={all.length} active={!status} onClick={() => setStatus("")} />
            {STATUSES.filter((s) => counts[s]).map((s) => (
              <StatusChip
                key={s}
                label={BOARD[s]?.label ?? s}
                count={counts[s] ?? 0}
                active={status === s}
                tone={s}
                onClick={() => setStatus(status === s ? "" : s)}
              />
            ))}
          </div>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search team or leader"
              aria-label="Search team or leader"
              className="max-w-xs"
            />
            {isAdmin && stations.length > 1 && (
              <NativeSelect aria-label="Station" value={station} onChange={(e) => setStation(e.target.value)} className="w-auto">
                <option value="">All stations</option>
                {stations.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </NativeSelect>
            )}
            <span className="ml-auto text-xs text-muted-foreground">
              {connected ? "Updates as answers come in" : "Refreshing every 10 seconds"}
            </span>
          </div>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="min-w-0">
              {shown.length === 0 ? (
                <EmptyState title="No leaders match">Clear the filters to see everyone.</EmptyState>
              ) : (
                <Board leaders={shown} canCall={(l) => isAdmin || l.station === me?.station} />
              )}
            </div>
            <VoicePanel leaders={all} />
          </div>
        </>
      )}
      {dialog === "calls" && <StartCallsDialog waiting={waiting} onClose={() => setDialog(null)} />}
      {dialog === "invite" && <InviteDialog onClose={() => setDialog(null)} />}
    </>
  );
}

const CHIP_DOT: Record<string, string> = {
  ESCALATED: "bg-escalated",
  DELAYED: "bg-amber",
  NO_ANSWER: "bg-[#8a94a6]",
  CALLING: "bg-cyan",
  PENDING: "bg-[#3a4766]",
  CONFIRMED: "bg-confirmed",
};

function StatusChip({
  label,
  count,
  active,
  tone,
  onClick,
}: {
  label: string;
  count: number;
  active: boolean;
  tone?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-[13px] transition-colors",
        active ? "border-violet/60 bg-violet/15 text-foreground" : "bg-card text-muted-foreground hover:bg-accent hover:text-foreground",
      )}
    >
      {tone && <span className={cn("size-2 rounded-full", CHIP_DOT[tone])} aria-hidden />}
      {label}
      <span className={cn("tabular-nums", active ? "text-[#c4b5fd]" : "text-muted-foreground")}>{count}</span>
    </button>
  );
}

/** Control-room counts, straight from the leaders' call statuses. */
function ArrivalStats({ leaders }: { leaders: Leader[] }) {
  const by = (st: string) => leaders.filter((l) => l.status === st).length;
  const people = leaders.length;
  return (
    <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
      <StatCard label="Expected teams" value={people} icon={TrainFront} hint={`${new Set(leaders.map((l) => l.station)).size} stations`} />
      <StatCard label="Confirmed" value={by("CONFIRMED")} icon={CheckCircle2} tone={by("CONFIRMED") ? "success" : undefined} hint="on their way" />
      <StatCard label="On a call now" value={by("CALLING")} icon={PhoneCall} hint="voice agent" />
      <StatCard label="Delayed" value={by("DELAYED")} icon={Clock} tone={by("DELAYED") ? "warning" : undefined} hint="new time below" />
      <StatCard label="Unreachable" value={by("NO_ANSWER")} icon={PhoneMissed} tone={by("NO_ANSWER") ? "warning" : undefined} hint="will retry" />
      <StatCard label="Need a person" value={by("ESCALATED")} icon={AlertOctagon} tone={by("ESCALATED") ? "error" : undefined} hint="escalated" />
    </div>
  );
}

const VOICE_ORDER = ["CALLING", "ESCALATED", "NO_ANSWER", "DELAYED", "CONFIRMED"];
const VOICE_TEXT: Record<string, string> = {
  CALLING: "Call in progress",
  ESCALATED: "Escalation required",
  NO_ANSWER: "Call unanswered",
  DELAYED: "Delay reported on the call",
  CONFIRMED: "Arrival confirmed",
};

/** What the voice agent has done with each leader so far (status and attempts; the API keeps no per-call timestamps). */
function VoicePanel({ leaders }: { leaders: Leader[] }) {
  const touched = leaders
    .filter((l) => l.attempts > 0 || l.status === "CALLING")
    .sort((a, b) => VOICE_ORDER.indexOf(a.status) - VOICE_ORDER.indexOf(b.status));
  return (
    <aside className="h-fit rounded-xl border bg-card">
      <div className="flex items-center gap-2 border-b px-4 py-3">
        <Bot className="size-4 text-cyan" />
        <p className="text-sm font-medium">Voice agent activity</p>
        <span className="ml-auto text-xs text-muted-foreground tabular-nums">
          {leaders.reduce((n, l) => n + l.attempts, 0)} calls
        </span>
      </div>
      {touched.length === 0 ? (
        <p className="px-4 py-8 text-center text-[13px] text-muted-foreground">No calls yet. Start calls, or call one leader from the board.</p>
      ) : (
        <ul className="max-h-[28rem] divide-y overflow-y-auto">
          {touched.map((l) => (
            <li key={l.row_id} className="flex items-start gap-2.5 px-4 py-2.5 text-[13px]">
              <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", CHIP_DOT[l.status] ?? "bg-[#3a4766]")} aria-hidden />
              <div className="min-w-0">
                <p className="truncate font-medium">{l.group_name}</p>
                <p className="text-xs text-muted-foreground">
                  {VOICE_TEXT[l.status] ?? l.status} · {plural(l.attempts, "attempt")}
                  {l.coordinator ? ` · coordinator ${l.coordinator}` : ""}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="border-t px-4 py-2.5 text-[11px] text-muted-foreground">
        Changing a status by hand needs backend support; use a call, or edit the Leaders tab.
      </p>
    </aside>
  );
}
