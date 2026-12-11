import { EyeOff, Gavel, Play, Trophy } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  type Leaderboard,
  type Panels,
  type Progress,
  type ProposalRef,
  useJudgingProgress,
  useLeaderboard,
  usePanels,
  usePlanPanels,
  usePublishResults,
  useSettings,
  useSimulateJudges,
} from "@/api/queries";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTime, plural } from "@/lib/utils";

function proposalToast(p: ProposalRef) {
  if (p.status === "PENDING") toast.success(`${p.title} is waiting in Approvals.`);
  else if (p.status === "EXECUTED") toast.success(`${p.title}: done.`, { description: p.result });
  else toast.error(`${p.title}: ${p.error || p.status}`);
}

function Bar({ value, max, label }: { value: number; max: number; label: string }) {
  const pct = max ? Math.round((value / max) * 100) : 0;
  return (
    <span className="block h-1.5 rounded-full bg-muted" role="meter" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
      <span className={pct === 100 ? "block h-1.5 rounded-full bg-confirmed" : "block h-1.5 rounded-full bg-rail"} style={{ width: `${pct}%` }} />
    </span>
  );
}

function Schedule({ panels }: { panels: Panels }) {
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        {plural(panels.conflicts_avoided.length, "conflict of interest", "conflicts of interest")} kept apart: no judge sees a team from their own college.
      </p>
      <div className="grid gap-4 lg:grid-cols-3">
        {panels.panels.map((p) => (
          <Card key={p.room}>
            <CardHeader>
              <CardTitle>{p.room}</CardTitle>
              <p className="text-sm text-muted-foreground">{p.judge_names.map((j) => j.name).join(", ")}</p>
            </CardHeader>
            <CardContent>
              <ol className="space-y-1.5 text-sm">
                {p.slots.map((s) => (
                  <li key={s.team_id} className="grid grid-cols-[5.5rem_1fr] gap-2">
                    <span className="tabular-nums text-muted-foreground">{formatTime(s.start)}</span>
                    <span className="font-medium">{s.team_name}</span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

function Scoring({ progress, names }: { progress: Progress; names: Map<string, string> }) {
  const [all, setAll] = useState(false);
  const shown = all ? progress.missing : progress.missing.slice(0, 15);
  const overdue = progress.missing.filter((m) => m.overdue);
  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="space-y-2 p-5">
          <p className="text-2xl font-semibold tabular-nums">
            {progress.submitted} <span className="text-base font-normal text-muted-foreground">of {progress.expected} scores in</span>
          </p>
          <Bar value={progress.submitted} max={progress.expected} label="Scores in" />
        </CardContent>
      </Card>
      <section>
        <h2 className="mb-3">By judge</h2>
        <ul className="grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
          {progress.judges.map((j) => (
            <li key={j.judge_id} className="space-y-1 text-sm">
              <div className="flex justify-between gap-2">
                <span>{names.get(j.judge_id) ?? j.judge_id}</span>
                <span className="tabular-nums text-muted-foreground">
                  {j.submitted}/{j.expected}
                </span>
              </div>
              <Bar value={j.submitted} max={j.expected} label={`${names.get(j.judge_id) ?? j.judge_id} scores`} />
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h2 className="mb-1">Missing scores</h2>
        <p className="mb-3 text-sm text-muted-foreground">
          {progress.missing.length === 0 ? "Every score is in." : `${progress.missing.length} still to come; ${overdue.length} past the team's slot.`}
        </p>
        {progress.missing.length > 0 && (
          <div className="rounded-lg border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Judge</TableHead>
                  <TableHead>Team</TableHead>
                  <TableHead className="hidden sm:table-cell">Room</TableHead>
                  <TableHead>Slot ended</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((m) => (
                  <TableRow key={`${m.judge_id}-${m.team_id}`}>
                    <TableCell>{m.judge_name}</TableCell>
                    <TableCell>{m.team_name}</TableCell>
                    <TableCell className="hidden sm:table-cell">{m.room}</TableCell>
                    <TableCell>
                      {formatTime(m.end)} {m.overdue && <Badge tone="escalated">Overdue</Badge>}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {shown.length < progress.missing.length && (
              <button type="button" className="w-full border-t py-2 text-sm text-primary hover:bg-muted/50" onClick={() => setAll(true)}>
                Show all {progress.missing.length}
              </button>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

function Standings({ board, names, track, setTrack }: { board: Leaderboard; names: Map<string, string>; track: string; setTrack: (t: string) => void }) {
  const [revealed, setRevealed] = useState(false);
  if (!board.released && !revealed)
    return (
      <EmptyState
        title="Results are hidden until you release them"
        action={
          <Button variant="outline" onClick={() => setRevealed(true)}>
            Show leaderboard
          </Button>
        }
      >
        Keeps standings off shared screens while scoring is still open. Showing it here does not publish anything.
      </EmptyState>
    );
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        {board.released ? <Badge tone="confirmed">Released</Badge> : <Badge tone="amber"><EyeOff className="size-3" /> Not released, visible to you only</Badge>}
        <NativeSelect aria-label="Track" value={track} onChange={(e) => setTrack(e.target.value)} className="ml-auto w-auto">
          <option value="">All tracks</option>
          {board.tracks.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </NativeSelect>
      </div>
      {board.action_items.length > 0 && (
        <Card className="border-amber">
          <CardContent className="p-4 text-sm">
            <p className="mb-1 font-medium">Decide before releasing</p>
            <ul className="list-disc space-y-1 pl-5">
              {board.action_items.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {board.overall.length === 0 ? (
        <EmptyState title="No scores yet">Standings appear as judges send scores.</EmptyState>
      ) : (
        <div className="rounded-lg border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-14 text-right">Rank</TableHead>
                <TableHead>Team</TableHead>
                <TableHead className="hidden md:table-cell">Track</TableHead>
                <TableHead className="text-right">Score</TableHead>
                <TableHead className="hidden text-right sm:table-cell">Raw avg</TableHead>
                <TableHead className="hidden lg:table-cell">Tie-break</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {board.overall.map((s) => (
                <TableRow key={s.team_id}>
                  <TableCell className="text-right font-semibold tabular-nums">
                    {s.rank}
                    {s.tied && "="}
                  </TableCell>
                  <TableCell>
                    <span className="font-medium">{s.team_name}</span>
                    <span className="ml-2 text-xs text-muted-foreground">{plural(s.judges, "judge")}</span>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">{s.track}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.score.toFixed(3)}</TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">{s.raw.toFixed(2)}</TableCell>
                  <TableCell className="hidden text-sm text-muted-foreground lg:table-cell">{s.tie_break}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <section>
        <h2 className="mb-1">Judge leniency</h2>
        <p className="mb-3 text-sm text-muted-foreground">Scores are normalised per judge, so a harsh or lenient judge does not tilt the ranking.</p>
        <ul className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
          {board.judges.map((j) => (
            <li key={j.judge_id} className="flex justify-between rounded-md border bg-card px-3 py-2">
              <span>{names.get(j.judge_id) ?? j.judge_id}</span>
              <span className="tabular-nums text-muted-foreground">
                avg {j.mean.toFixed(1)}, spread {j.std.toFixed(1)}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export function JudgingPage() {
  const settings = useSettings();
  const panels = usePanels();
  const progress = useJudgingProgress();
  const [track, setTrack] = useState("");
  const board = useLeaderboard(track);
  const plan = usePlanPanels();
  const publish = usePublishResults();
  const simulate = useSimulateJudges();
  const names = new Map((panels.data?.panels ?? []).flatMap((p) => p.judge_names.map((j) => [j.judge_id, j.name] as const)));
  const approved = panels.data?.approved ?? false;
  const fail = (e: Error) => toast.error(e.message);

  return (
    <>
      <PageHeader
        title="Judging"
        description="Panels and slots, scoring progress, and the leaderboard."
        actions={
          <>
            {!approved && (
              <Button onClick={() => plan.mutate(undefined, { onSuccess: proposalToast, onError: fail })} disabled={plan.isPending}>
                <Gavel /> Plan panels
              </Button>
            )}
            {approved && settings.data?.mode === "fake" && (
              <Button
                variant="outline"
                disabled={simulate.isPending}
                onClick={() => simulate.mutate(undefined, { onSuccess: (r) => toast.success(`Simulated judges sent ${plural(r.submitted, "score")}.`), onError: fail })}
              >
                <Play /> Simulate judges
              </Button>
            )}
            {approved && (
              <Button onClick={() => publish.mutate(undefined, { onSuccess: proposalToast, onError: fail })} disabled={publish.isPending || board.data?.released}>
                <Trophy /> {board.data?.released ? "Results released" : "Release results"}
              </Button>
            )}
          </>
        }
      />
      {panels.error ? (
        <ErrorState error={panels.error} onRetry={() => void panels.refetch()} />
      ) : !panels.data ? (
        <Loading rows={6} />
      ) : !approved ? (
        <EmptyState title="No judging schedule approved yet">
          Plan panels to assign judges to rooms and teams to slots. Judges get their scoring links once you approve it.
        </EmptyState>
      ) : (
        <Tabs defaultValue="scoring">
          <TabsList className="mb-4">
            <TabsTrigger value="scoring">Scoring{progress.data ? ` (${progress.data.submitted}/${progress.data.expected})` : ""}</TabsTrigger>
            <TabsTrigger value="schedule">Schedule</TabsTrigger>
            <TabsTrigger value="leaderboard">Leaderboard</TabsTrigger>
          </TabsList>
          <TabsContent value="scoring">
            {progress.error ? <ErrorState error={progress.error} onRetry={() => void progress.refetch()} /> : !progress.data ? <Loading rows={6} /> : <Scoring progress={progress.data} names={names} />}
          </TabsContent>
          <TabsContent value="schedule">
            <Schedule panels={panels.data} />
          </TabsContent>
          <TabsContent value="leaderboard">
            {board.error ? <ErrorState error={board.error} onRetry={() => void board.refetch()} /> : !board.data ? <Loading rows={8} /> : <Standings board={board.data} names={names} track={track} setTrack={setTrack} />}
          </TabsContent>
        </Tabs>
      )}
    </>
  );
}
