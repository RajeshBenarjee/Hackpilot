import { BedDouble, Bus } from "lucide-react";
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
  useTeamArrivals,
} from "@/api/queries";
import { useSession } from "@/api/session";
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
      {Array.from({ length: capacity }, (_, i) => (
        <span key={i} className={cn("size-2.5 rounded-sm", i < used ? "bg-rail" : "border border-border")} />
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
            <h2 className="mb-3">{building}</h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {shown.map((r) => (
                <li key={r.room_id} className="rounded-lg border bg-card p-4">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <p className="font-semibold">
                      {r.room_id} <span className="text-sm font-normal text-muted-foreground">floor {r.floor}</span>
                    </p>
                    <Badge tone={r.gender === "female" ? "amber" : "rail"} className="capitalize">
                      {r.gender}
                    </Badge>
                  </div>
                  <Beds used={r.occupants.length} capacity={r.capacity} />
                  <ul className="mt-3 space-y-0.5 text-sm">
                    {r.occupants.length === 0 ? (
                      <li className="text-muted-foreground">Empty</li>
                    ) : (
                      r.occupants.map((o) => (
                        <li key={o.participant_id} className={cn(needle && o.name.toLowerCase().includes(needle) && "font-semibold text-rail")}>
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
          <ol className="divide-y rounded-lg border bg-card">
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
                          <span className={cn("ml-2 text-xs", a.delay_minutes > 0 ? "text-[#7a5300]" : "text-muted-foreground")}>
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
                  <span className="mt-1 block h-1.5 rounded-full bg-muted">
                    <span className="block h-1.5 rounded-full bg-rail" style={{ width: `${Math.min(100, (t.seats_used / t.capacity) * 100)}%` }} />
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

/* ----------------------------------------------------------------- Page */

export function LogisticsPage() {
  const me = useSession().data;
  const isAdmin = me?.role === "admin";
  const rooms = useRooms(isAdmin);
  const pickups = usePickups();
  const arrivals = useTeamArrivals();
  const replans = useReplans(isAdmin);
  const plan = usePlan();
  const run = (what: "rooms" | "pickups") => plan.mutate(what, { onSuccess: planToast, onError: (e) => toast.error(e.message) });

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
      <NotPlanned what="pickups" onPlan={isAdmin ? () => run("pickups") : undefined} busy={plan.isPending} />
    ) : (
      <PickupsTab pickups={pickups.data} arrivals={arrivals.data} />
    );

  if (!isAdmin)
    return (
      <>
        <PageHeader title="Pickups" description={`Trips from ${me?.station || "your station"} to the venue. Late teams move to later trips once the organizers approve.`} />
        {pickupsBody}
      </>
    );

  return (
    <>
      <PageHeader
        title="Logistics"
        description="Rooms and station pickups. Nothing is saved or sent until you approve a plan."
        actions={
          // Before a plan exists its tab offers "Plan ..."; afterwards, a new plan starts here.
          <>
            {rooms.data?.approved && (
              <Button variant="outline" onClick={() => run("rooms")} disabled={plan.isPending}>
                <BedDouble /> New room plan
              </Button>
            )}
            {pickups.data?.approved && (
              <Button variant="outline" onClick={() => run("pickups")} disabled={plan.isPending}>
                <Bus /> New pickup plan
              </Button>
            )}
          </>
        }
      />
      <Tabs defaultValue="rooms">
        <TabsList className="mb-4">
          <TabsTrigger value="rooms">Rooms</TabsTrigger>
          <TabsTrigger value="pickups">Pickups</TabsTrigger>
          <TabsTrigger value="replans">Re-plans{replans.data?.length ? ` (${replans.data.length})` : ""}</TabsTrigger>
        </TabsList>
        <TabsContent value="rooms">
          {rooms.error ? (
            <ErrorState error={rooms.error} onRetry={() => void rooms.refetch()} />
          ) : !rooms.data ? (
            <Loading rows={6} />
          ) : !rooms.data.approved ? (
            <NotPlanned what="rooms" onPlan={() => run("rooms")} busy={plan.isPending} />
          ) : (
            <RoomsTab rooms={rooms.data} />
          )}
        </TabsContent>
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
