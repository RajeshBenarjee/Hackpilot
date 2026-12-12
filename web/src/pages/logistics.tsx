import { AlertTriangle, BedDouble, BedSingle, Bus, CheckCircle2, Clock, DoorOpen, Route, Sparkles, TrainFront, UsersRound } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import {
  type Pickups,
  type ProposalRef,
  type Replan,
  type Rooms,
  type TeamArrival,
  usePickups,
  usePlan,
  useReplans,
  useRooms,
  useProposals,
  useTeamArrivals,
} from "@/api/queries";
import { useSession } from "@/api/session";
import { NotConnected, StatCard, StatGrid } from "@/components/kpi";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn, formatDateTime, formatTime, plural } from "@/lib/utils";

function planToast(p: ProposalRef) {
  if (p.status === "PENDING") toast.success(`${p.title} is waiting in Approvals.`, { description: p.summary });
  else if (p.status === "EXECUTED") toast.success(`${p.title} done.`, { description: p.result });
  else toast.error(`${p.title}: ${p.error || p.status}`);
}

function NotPlanned({ what, onPlan, busy }: { what: "rooms" | "pickups"; onPlan?: () => void; busy: boolean }) {
  return (
    <EmptyState
      title={what === "rooms" ? "No room plan approved yet" : "No pickup plan approved yet"}
      action={
        onPlan && (
          <Button onClick={onPlan} disabled={busy}>
            {what === "rooms" ? "Plan rooms" : "Plan pickups"}
          </Button>
        )
      }
    >
      {onPlan
        ? "HackPilot proposes an assignment. Nothing is saved or sent until you approve it."
        : "The organizers have not approved pickups yet. Your trips appear here once they do."}
    </EmptyState>
  );
}

/* ---------------------------------------------------------------- Rooms */

function Beds({ used, capacity }: { used: number; capacity: number }) {
  return (
    <span className="flex gap-1" aria-label={`${used} of ${capacity} beds taken`}>
      {used > capacity && <span className="sr-only">Over capacity</span>}
      {Array.from({ length: capacity }, (_, i) => (
        <span key={i} className={cn("h-1.5 flex-1 rounded-full", i < used ? (used > capacity ? "bg-escalated" : "bg-violet") : "bg-white/[0.07]")} />
      ))}
    </span>
  );
}

function RoomsTab({ rooms }: { rooms: Rooms }) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const buildings = useMemo(() => {
    const by = new Map<string, Rooms["rooms"]>();
    for (const r of rooms.rooms) by.set(r.building, [...(by.get(r.building) ?? []), r]);
    return [...by.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [rooms.rooms]);
  const housed = rooms.rooms.reduce((n, r) => n + r.occupants.length, 0);
  const matches = (r: Rooms["rooms"][number]) =>
    !needle || r.room_id.toLowerCase().includes(needle) || r.occupants.some((o) => o.name.toLowerCase().includes(needle));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm">
          <span className="font-semibold tabular-nums">
            {housed} of {rooms.guests}
          </span>{" "}
          guests have a bed ({rooms.beds} beds in {plural(rooms.rooms.length, "room")}).
        </p>
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Find a guest or room"
          aria-label="Find a guest or room"
          className="ml-auto max-w-xs"
        />
      </div>

      {rooms.unassigned.length > 0 && (
        <Card className="border-escalated/40">
          <CardHeader>
            <CardTitle className="text-escalated">Without a bed ({rooms.unassigned.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {rooms.unassigned.map((u) => (
                <li key={u.participant_id}>
                  <span className="font-medium">{u.name}</span> <span className="text-muted-foreground">{u.reason}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {buildings.map(([building, list]) => {
        const shown = list.filter(matches);
        if (shown.length === 0) return null;
        return (
          <section key={building}>
            <h2 className="mb-3 text-sm text-muted-foreground">{building}</h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {shown.map((r) => (
                <li
                  key={r.room_id}
                  className={cn("rounded-xl border bg-card p-4", r.occupants.length > r.capacity && "border-escalated/50")}
                >
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <p className="font-semibold">
                      {r.room_id} <span className="text-sm font-normal text-muted-foreground">floor {r.floor}</span>
                    </p>
                    <Badge tone={r.gender === "female" ? "cyan" : r.gender === "male" ? "rail" : "neutral"} className="capitalize">
                      {r.gender}
                    </Badge>
                  </div>
                  <Beds used={r.occupants.length} capacity={r.capacity} />
                  <p className="mt-1.5 text-xs text-muted-foreground tabular-nums">
                    {r.occupants.length}/{r.capacity} beds
                    {r.occupants.length > r.capacity && <span className="ml-1 text-[#f87171]">over capacity</span>}
                  </p>
                  <ul className="mt-3 space-y-0.5 text-sm">
                    {r.occupants.length === 0 ? (
                      <li className="text-muted-foreground">Empty</li>
                    ) : (
                      r.occupants.map((o) => (
                        <li key={o.participant_id} className={cn(needle && o.name.toLowerCase().includes(needle) && "font-semibold text-[#c4b5fd]")}>
                          {o.name}
                        </li>
                      ))
                    )}
                  </ul>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/* -------------------------------------------------------------- Pickups */

function arrivalNote(a: TeamArrival | undefined): string {
  if (!a) return "";
  if (a.delay_minutes > 0) return `${a.delay_minutes} min late, now ${formatTime(a.effective)}`;
  return a.expected ? `due ${formatTime(a.expected)}` : "";
}

function PickupsTab({ pickups, arrivals }: { pickups: Pickups; arrivals: TeamArrival[] }) {
  const byTeam = useMemo(() => new Map(arrivals.map((a) => [a.team_id, a])), [arrivals]);
  const stations = useMemo(() => {
    const by = new Map<string, Pickups["trips"]>();
    for (const t of pickups.trips) by.set(t.station, [...(by.get(t.station) ?? []), t]);
    return [...by.entries()]
      .map(([station, trips]) => [station, [...trips].sort((a, b) => a.pickup_at.localeCompare(b.pickup_at))] as const)
      .sort(([a], [b]) => a.localeCompare(b));
  }, [pickups.trips]);

  return (
    <div className="space-y-6">
      {pickups.unserved.length > 0 && (
        <Card className="border-escalated/40">
          <CardHeader>
            <CardTitle className="text-escalated">Not on any trip ({pickups.unserved.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {pickups.unserved.map((u) => (
                <li key={u.team_id}>
                  <span className="font-medium">{u.name}</span> <span className="text-muted-foreground">{u.reason}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {stations.length === 0 && <EmptyState title="No trips">No team needs a pickup at this station.</EmptyState>}
      {stations.map(([station, trips]) => (
        <section key={station}>
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2>{station}</h2>
            <p className="text-sm text-muted-foreground">
              {plural(trips.length, "trip")}, coordinator {trips[0]?.coordinator || "not set"}
            </p>
          </div>
          <ol className="divide-y rounded-xl border bg-card">
            {trips.map((t) => (
              <li key={t.trip_id} className="grid gap-3 p-4 sm:grid-cols-[6rem_1fr_9rem] sm:items-start">
                <div>
                  <p className="text-xl font-semibold tabular-nums">{formatTime(t.pickup_at)}</p>
                  <p className="flex items-center gap-1 text-xs text-muted-foreground">
                    <Bus className="size-3.5" aria-hidden /> {t.vehicle_id}
                  </p>
                </div>
                <ul className="space-y-1 text-sm">
                  {t.teams.map((team) => {
                    const a = byTeam.get(team.team_id);
                    const misses = a?.effective && new Date(a.effective) > new Date(t.pickup_at);
                    return (
                      <li key={team.team_id}>
                        <span className="font-medium">{team.name}</span>
                        {misses && <Badge tone="escalated" className="ml-2">Misses this pickup</Badge>}
                        {a && (
                          <span className={cn("ml-2 text-xs", a.delay_minutes > 0 ? "text-[#fbbf24]" : "text-muted-foreground")}>
                            {plural(a.people, "person", "people")}, {arrivalNote(a)}
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ul>
                <div className="text-sm sm:text-right">
                  <p className="tabular-nums">
                    {t.seats_used}/{t.capacity} seats
                  </p>
                  <span className="mt-1 block h-1.5 rounded-full bg-white/[0.06]">
                    <span className="block h-1.5 rounded-full bg-cyan/80" style={{ width: `${Math.min(100, (t.seats_used / t.capacity) * 100)}%` }} />
                  </span>
                </div>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------- Re-plans */

function ReplansTab({ replans }: { replans: Replan[] }) {
  if (replans.length === 0)
    return <EmptyState title="No re-plans yet">When a team reports a delay that moves its pickup, the new plan shows up here.</EmptyState>;
  return (
    <ol className="space-y-4">
      {replans.map((r) => (
        <li key={r.proposal_id}>
          <Card>
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>{r.title}</CardTitle>
                <p className="text-sm text-muted-foreground">
                  Proposed {formatDateTime(r.created_at)}
                  {r.decided_at && `; decided ${formatDateTime(r.decided_at)} by ${r.decided_by}`}
                </p>
              </div>
              <StatusBadge status={r.status} />
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Team</TableHead>
                    <TableHead>Before</TableHead>
                    <TableHead>After</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {r.changes.map((c) => (
                    <TableRow key={c.team_id}>
                      <TableCell className="font-medium">{c.team_name}</TableCell>
                      <TableCell className="text-muted-foreground">{c.before}</TableCell>
                      <TableCell>{c.after}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {r.status === "PENDING" && (
                <Button size="sm" className="mt-3" asChild>
                  <Link to="/approvals">Review in Approvals</Link>
                </Button>
              )}
            </CardContent>
          </Card>
        </li>
      ))}
    </ol>
  );
}

/* ----------------------------------------------------------------- Pages */

/** A plan of this kind waiting in Approvals: never show it as confirmed. */
function PendingPlan({ kind, label }: { kind: string; label: string }) {
  const pending = useProposals("PENDING");
  const waiting = (pending.data ?? []).filter((p) => p.kind === kind);
  if (waiting.length === 0) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-violet/30 bg-violet/[0.07] px-4 py-3 text-sm">
      <Sparkles className="size-4 text-[#a78bfa]" />
      <span className="flex-1">
        <span className="font-medium">A new {label} is waiting for approval.</span>{" "}
        <span className="text-muted-foreground">What you see below is the last approved plan; the proposal changes nothing until you approve it.</span>
      </span>
      <Button size="sm" asChild>
        <Link to="/approvals">Review in Approvals</Link>
      </Button>
    </div>
  );
}

function RoomStats({ rooms }: { rooms: Rooms }) {
  const housed = rooms.rooms.reduce((n, r) => n + r.occupants.length, 0);
  const used = rooms.rooms.filter((r) => r.occupants.length > 0).length;
  const over = rooms.rooms.filter((r) => r.occupants.length > r.capacity).length;
  return (
    <StatGrid className="mb-6">
      <StatCard label="Total rooms" value={rooms.rooms.length} icon={DoorOpen} hint={`${rooms.beds} beds`} />
      <StatCard label="Occupied rooms" value={used} icon={BedDouble} hint={`${rooms.rooms.length - used} available`} />
      <StatCard label="Remaining beds" value={Math.max(0, rooms.beds - housed)} icon={BedSingle} hint={`${housed} beds taken`} />
      <StatCard
        label="Allocation"
        value={rooms.guests ? `${Math.round((housed / rooms.guests) * 100)}%` : "–"}
        icon={CheckCircle2}
        hint={`${housed} of ${rooms.guests} guests housed`}
        tone={rooms.unassigned.length ? "warning" : "success"}
      />
      <StatCard
        label="Constraint issues"
        value={rooms.unassigned.length + over}
        icon={AlertTriangle}
        hint={over ? `${over} over capacity` : rooms.unassigned.length ? "guests without a bed" : "none"}
        tone={rooms.unassigned.length + over ? "error" : undefined}
      />
    </StatGrid>
  );
}

export function AccommodationPage() {
  const rooms = useRooms();
  const plan = usePlan();
  const run = () => plan.mutate("rooms", { onSuccess: planToast, onError: (e) => toast.error(e.message) });
  return (
    <>
      <PageHeader
        title="Accommodation"
        description="Rooms by building, gender and capacity. HackPilot proposes the allocation; nothing is saved or emailed until you approve it."
        actions={
          rooms.data?.approved && (
            <Button variant="outline" onClick={run} disabled={plan.isPending}>
              <Sparkles /> New room plan
            </Button>
          )
        }
      />
      <PendingPlan kind="logistics.room_plan" label="room plan" />
      {rooms.error ? (
        <ErrorState error={rooms.error} onRetry={() => void rooms.refetch()} />
      ) : !rooms.data ? (
        <Loading rows={6} />
      ) : !rooms.data.approved ? (
        <NotPlanned what="rooms" onPlan={run} busy={plan.isPending} />
      ) : (
        <>
          <RoomStats rooms={rooms.data} />
          <RoomsTab rooms={rooms.data} />
          <NotConnected className="mt-6">
            Moving one guest by hand needs a backend endpoint. To change rooms now, edit the Rooms tab in the Sheet or run a new room plan.
          </NotConnected>
        </>
      )}
    </>
  );
}

function TransportStats({ pickups, arrivals }: { pickups: Pickups; arrivals: TeamArrival[] }) {
  const vehicles = new Set(pickups.trips.map((t) => t.vehicle_id)).size;
  const people = arrivals.reduce((n, a) => n + a.people, 0);
  const trains = arrivals.filter((a) => !/bus|mgbs|jbs/i.test(a.station)).length;
  const delayed = arrivals.filter((a) => a.delay_minutes > 0).length;
  return (
    <StatGrid className="mb-6">
      <StatCard label="Incoming teams" value={arrivals.length} icon={UsersRound} hint={plural(people, "person", "people")} />
      <StatCard label="Railway / bus" value={`${trains} / ${arrivals.length - trains}`} icon={TrainFront} hint="teams by arrival station" />
      <StatCard label="Pickup trips" value={pickups.trips.length} icon={Route} hint={`${plural(vehicles, "vehicle")} in use`} />
      <StatCard label="Delayed" value={delayed} icon={Clock} tone={delayed ? "warning" : undefined} hint="reported on calls" />
      <StatCard
        label="Not on a trip"
        value={pickups.unserved.length}
        icon={AlertTriangle}
        tone={pickups.unserved.length ? "error" : undefined}
        hint={pickups.unserved.length ? "need a decision" : "every team is covered"}
      />
    </StatGrid>
  );
}

export function TransportationPage() {
  const me = useSession().data;
  const isAdmin = me?.role === "admin";
  const pickups = usePickups();
  const arrivals = useTeamArrivals();
  const replans = useReplans(isAdmin);
  const plan = usePlan();
  const run = () => plan.mutate("pickups", { onSuccess: planToast, onError: (e) => toast.error(e.message) });

  const pickupsBody =
    pickups.error ?? arrivals.error ? (
      <ErrorState
        error={pickups.error ?? arrivals.error}
        onRetry={() => {
          void pickups.refetch();
          void arrivals.refetch();
        }}
      />
    ) : !pickups.data || !arrivals.data ? (
      <Loading rows={6} />
    ) : !pickups.data.approved ? (
      <NotPlanned what="pickups" onPlan={isAdmin ? run : undefined} busy={plan.isPending} />
    ) : (
      <PickupsTab pickups={pickups.data} arrivals={arrivals.data} />
    );

  if (!isAdmin)
    return (
      <>
        <PageHeader
          title="Pickups"
          description={`Trips from ${me?.station || "your station"} to the venue. Late teams move to later trips once the organizers approve.`}
        />
        {pickupsBody}
      </>
    );

  return (
    <>
      <PageHeader
        title="Transportation"
        description="Station pickups grouped by arrival time and vehicle. A delay reported on a call proposes a re-plan for you to approve."
        actions={
          pickups.data?.approved && (
            <Button variant="outline" onClick={run} disabled={plan.isPending}>
              <Bus /> New pickup plan
            </Button>
          )
        }
      />
      <PendingPlan kind="logistics.pickup_plan" label="pickup plan" />
      {pickups.data?.approved && arrivals.data && <TransportStats pickups={pickups.data} arrivals={arrivals.data} />}
      <Tabs defaultValue="pickups">
        <TabsList className="mb-4">
          <TabsTrigger value="pickups">Pickups</TabsTrigger>
          <TabsTrigger value="replans">Re-plans{replans.data?.length ? ` (${replans.data.length})` : ""}</TabsTrigger>
        </TabsList>
        <TabsContent value="pickups">{pickupsBody}</TabsContent>
        <TabsContent value="replans">
          {replans.error ? (
            <ErrorState error={replans.error} onRetry={() => void replans.refetch()} />
          ) : !replans.data ? (
            <Loading rows={4} />
          ) : (
            <ReplansTab replans={replans.data} />
          )}
        </TabsContent>
      </Tabs>
    </>
  );
}
