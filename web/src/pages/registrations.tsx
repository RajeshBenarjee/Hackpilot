import { RefreshCw, Send, Upload } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import {
  type IngestResult,
  type Participant,
  type Quality,
  type Team,
  useDataQuality,
  useIngest,
  useLeadersPreview,
  useLeadersSync,
  useParticipants,
  useSyncStatus,
  useTeams,
} from "@/api/queries";
import { type Column, DataTable } from "@/components/data-table";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { fieldLabel, issueLabel } from "@/lib/labels";
import { formatDateTime, plural } from "@/lib/utils";

function ingestMessage(r: IngestResult): string {
  return `${plural(r.received, "row")} read, ${r.new} new. Now ${plural(r.report.participants, "participant")} in ${plural(r.report.teams, "team")}.`;
}

function Issues({ codes, max = 2 }: { codes: string[]; max?: number }) {
  if (codes.length === 0) return <span className="text-muted-foreground" aria-label="None">–</span>;
  const shown = codes.slice(0, max);
  return (
    <span className="flex flex-wrap gap-1" title={codes.map(issueLabel).join(", ")}>
      {shown.map((c) => (
        <Badge key={c} tone={c.startsWith("TEAM_") ? "escalated" : "amber"}>
          {issueLabel(c)}
        </Badge>
      ))}
      {codes.length > max && <Badge tone="outline">+{codes.length - max}</Badge>}
    </span>
  );
}

/** The cleaning steps, in the order the cleaner applies them. */
function Funnel({ q }: { q: Quality }) {
  const rejected = q.rejected.length;
  const steps = [
    { figure: q.raw_rows, label: "sign-up rows received" },
    { figure: q.duplicates_merged, label: "duplicates merged" },
    { figure: rejected, label: "rejected" },
    { figure: q.participants, label: `participants in ${plural(q.teams, "team")}` },
  ];
  return (
    <Card className="mb-6">
      <CardContent className="grid grid-cols-2 gap-4 p-5 sm:grid-cols-3 lg:grid-cols-5">
        {steps.map((s, i) => (
          <div key={s.label} className={i > 0 ? "lg:border-l lg:pl-5" : undefined}>
            <p className="text-2xl font-semibold tabular-nums">{s.figure}</p>
            <p className="text-sm text-muted-foreground">{s.label}</p>
          </div>
        ))}
        <div className="lg:border-l lg:pl-5">
          <p className="text-2xl font-semibold tabular-nums">{Math.round(q.clean_share * 100)}%</p>
          <p className="text-sm text-muted-foreground">with no data problems</p>
        </div>
      </CardContent>
    </Card>
  );
}

function ParticipantsTab({ people, teams }: { people: Participant[]; teams: Team[] }) {
  const [track, setTrack] = useState("");
  const [bed, setBed] = useState("");
  const [onlyIssues, setOnlyIssues] = useState(false);
  const teamName = useMemo(() => new Map(teams.map((t) => [t.team_id, t.name])), [teams]);
  const tracks = useMemo(() => [...new Set(people.map((p) => p.track).filter(Boolean))].sort(), [people]);
  const rows = people.filter(
    (p) =>
      (!track || p.track === track) &&
      (!bed || String(p.needs_accommodation) === bed) &&
      (!onlyIssues || p.issues.length > 0),
  );
  const columns: Column<Participant>[] = [
    {
      key: "name",
      header: "Name",
      value: (p) => `${p.name} ${p.email}`,
      cell: (p) => (
        <div>
          <p className="font-medium">{p.name}</p>
          <p className="text-xs text-muted-foreground">{p.email || p.phone || "No contact"}</p>
        </div>
      ),
    },
    {
      key: "team",
      header: "Team",
      value: (p) => teamName.get(p.team_id) ?? "",
      cell: (p) => (
        <span>
          {teamName.get(p.team_id) ?? <span className="text-muted-foreground">No team</span>}
          {p.role === "leader" && <Badge tone="rail" className="ml-1.5">Leader</Badge>}
        </span>
      ),
    },
    { key: "college", header: "College", className: "hidden lg:table-cell" },
    { key: "track", header: "Track", className: "hidden md:table-cell" },
    {
      key: "bed",
      header: "Bed",
      className: "hidden sm:table-cell",
      value: (p) => (p.needs_accommodation ? "Yes" : "No"),
    },
    {
      key: "arrival",
      header: "Arrives",
      className: "hidden xl:table-cell",
      value: (p) => p.arrival_time ?? "",
      cell: (p) =>
        p.arrival_station ? (
          <div>
            <p>{p.arrival_station}</p>
            <p className="text-xs text-muted-foreground">{formatDateTime(p.arrival_time)}</p>
          </div>
        ) : (
          <span className="text-muted-foreground">Local</span>
        ),
    },
    {
      key: "issues",
      header: "Problems",
      value: (p) => p.issues.map(issueLabel).join(" "),
      cell: (p) => <Issues codes={p.issues} />,
    },
  ];
  return (
    <DataTable
      rows={rows}
      columns={columns}
      rowKey={(p) => p.id}
      searchPlaceholder="Search name, team, college"
      initialSort={{ key: "name" }}
      empty="No participants match these filters."
      toolbar={
        <>
          <NativeSelect aria-label="Track" value={track} onChange={(e) => setTrack(e.target.value)} className="w-auto">
            <option value="">All tracks</option>
            {tracks.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </NativeSelect>
          <NativeSelect aria-label="Needs a bed" value={bed} onChange={(e) => setBed(e.target.value)} className="w-auto">
            <option value="">Bed: any</option>
            <option value="true">Needs a bed</option>
            <option value="false">No bed needed</option>
          </NativeSelect>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} className="size-4 accent-rail" />
            Only with problems
          </label>
        </>
      }
    />
  );
}

function TeamsTab({ teams, people }: { teams: Team[]; people: Participant[] }) {
  const [syncing, setSyncing] = useState(false);
  const person = useMemo(() => new Map(people.map((p) => [p.id, p.name])), [people]);
  const columns: Column<Team>[] = [
    { key: "name", header: "Team", cell: (t) => <span className="font-medium">{t.name}</span> },
    {
      key: "leader",
      header: "Leader",
      value: (t) => person.get(t.leader_participant_id) ?? "",
      cell: (t) => person.get(t.leader_participant_id) ?? <span className="text-muted-foreground">None</span>,
    },
    { key: "size", header: "Size", className: "text-right tabular-nums" },
    { key: "track", header: "Track", className: "hidden md:table-cell" },
    { key: "college", header: "College", className: "hidden lg:table-cell" },
    { key: "issues", header: "Problems", value: (t) => t.issues.map(issueLabel).join(" "), cell: (t) => <Issues codes={t.issues} /> },
  ];
  return (
    <>
      <DataTable
        rows={teams}
        columns={columns}
        rowKey={(t) => t.team_id}
        searchPlaceholder="Search teams"
        initialSort={{ key: "name" }}
        toolbar={
          <Button variant="outline" size="sm" onClick={() => setSyncing(true)}>
            <Send /> Send leaders to arrivals
          </Button>
        }
      />
      {syncing && <LeadersDialog onClose={() => setSyncing(false)} />}
    </>
  );
}

function LeadersDialog({ onClose }: { onClose: () => void }) {
  const preview = useLeadersPreview(true);
  const sync = useLeadersSync();
  const run = () =>
    sync.mutate(undefined, {
      onSuccess: (r) => {
        toast.success(`Leaders sent to arrivals: ${r.inserted} added, ${r.updated} updated, ${r.unchanged} unchanged.`);
        if (r.conflicts.length) toast.warning(`${plural(r.conflicts.length, "row")} changed in the Sheet and were left alone.`);
        onClose();
      },
      onError: (e) => toast.error(e.message),
    });
  const rows = preview.data?.rows ?? [];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Send team leaders to arrivals</DialogTitle>
          <DialogDescription>
            Writes each leader to the Leaders tab so arrival calls can reach them. Rows a coordinator already edited are kept.
          </DialogDescription>
        </DialogHeader>
        {preview.isPending ? (
          <Loading rows={4} />
        ) : preview.error ? (
          <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />
        ) : (
          <div className="max-h-[50vh] space-y-4 overflow-y-auto">
            <p className="text-sm">{plural(rows.length, "leader")} ready to send.</p>
            {rows.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Leader</TableHead>
                    <TableHead>Team</TableHead>
                    <TableHead className="hidden sm:table-cell">Station</TableHead>
                    <TableHead className="hidden sm:table-cell">Expected</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((r) => (
                    <TableRow key={r.row_id}>
                      <TableCell>{r.leader_name}</TableCell>
                      <TableCell>{r.group_name}</TableCell>
                      <TableCell className="hidden sm:table-cell">{r.station}</TableCell>
                      <TableCell className="hidden sm:table-cell">{r.expected_arrival}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            {preview.data && preview.data.skipped.length > 0 && (
              <div>
                <p className="mb-1 text-sm font-medium">Not sent yet</p>
                <ul className="space-y-1 text-sm text-muted-foreground">
                  {preview.data.skipped.map((s) => (
                    <li key={s.team_id}>
                      {s.team_id}: {s.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={run} disabled={!rows.length || sync.isPending}>
            {sync.isPending ? "Sending…" : `Send ${plural(rows.length, "leader")}`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function CountTable({ title, counts, label, empty }: { title: string; counts: Record<string, number>; label: (k: string) => string; empty: string }) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const max = entries[0]?.[1] ?? 1;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {entries.length === 0 ? (
          <p className="text-sm text-muted-foreground">{empty}</p>
        ) : (
          <ul className="space-y-2">
            {entries.map(([k, n]) => (
              <li key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-3 text-sm">
                <span>{label(k)}</span>
                <span className="tabular-nums">{n}</span>
                <span className="col-span-2 h-1 rounded-full bg-muted">
                  <span className="block h-1 rounded-full bg-rail/60" style={{ width: `${(n / max) * 100}%` }} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function QualityTab({ q }: { q: Quality }) {
  const problems = { ...q.issue_counts, ...q.team_issue_counts };
  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        <CountTable title="Problems found" counts={problems} label={issueLabel} empty="No problems found." />
        <CountTable title="Rejected, by reason" counts={q.rejected_by_reason} label={issueLabel} empty="No sign-ups rejected." />
        <CountTable title="Values tidied up" counts={q.standardized} label={fieldLabel} empty="Nothing needed tidying." />
      </div>
      <section>
        <h2 className="mb-3">Rejected sign-ups</h2>
        <DataTable
          rows={q.rejected}
          rowKey={(r) => r.raw_id}
          empty="No sign-ups were rejected."
          columns={[
            { key: "name", header: "Name", cell: (r) => r.name || <span className="text-muted-foreground">No name</span> },
            { key: "team", header: "Team", className: "hidden sm:table-cell" },
            { key: "email", header: "Contact", className: "hidden md:table-cell", value: (r) => r.email || r.phone },
            { key: "reasons", header: "Why", value: (r) => r.reasons.map(issueLabel).join(", ") },
          ]}
        />
      </section>
      <section>
        <h2 className="mb-3">Duplicates merged</h2>
        <DataTable
          rows={q.merges}
          rowKey={(m) => `${m.kept}-${m.merged}`}
          empty="No duplicates found."
          columns={[
            { key: "kept", header: "Kept" },
            { key: "merged", header: "Merged into it" },
            { key: "matched_on", header: "Matched on" },
          ]}
        />
      </section>
    </div>
  );
}

function ActionsTab({ q }: { q: Quality }) {
  if (q.action_items.length === 0)
    return <EmptyState title="Nothing to follow up">Every team and sign-up passed the checks.</EmptyState>;
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {q.action_items.map((a) => (
        <li key={`${a.kind}-${a.id}`} className="flex flex-wrap items-start justify-between gap-2 px-4 py-3">
          <div>
            <p className="font-medium">{a.title}</p>
            <p className="text-sm text-muted-foreground">{a.reason}</p>
          </div>
          <Badge tone={a.kind === "team" ? "escalated" : "amber"}>{a.kind === "team" ? "Team" : "Sign-up"}</Badge>
        </li>
      ))}
    </ul>
  );
}

function every(seconds: number): string {
  return seconds % 60 === 0 ? plural(seconds / 60, "minute") : plural(seconds, "second");
}

/** One line under the header: when the Form was last read, or why it could not be. */
function FormSyncError() {
  const { data } = useSyncStatus();
  if (!data || data.ok) return null;
  return (
    <p role="alert" className="mb-4 rounded-lg border border-escalated/40 bg-escalated/5 p-3 text-sm">
      <span className="font-medium text-escalated">The sign-up form could not be read. </span>
      {data.error} {data.at && <span className="text-muted-foreground">(tried {formatDateTime(data.at)})</span>}
    </p>
  );
}

function FormSyncNote() {
  const { data } = useSyncStatus();
  if (!data?.ok) return null;
  const timer = data.interval_seconds > 0 ? ` Checked every ${every(data.interval_seconds)}.` : "";
  return (
    <span className="mt-1 block text-xs">
      {data.at ? `Form last read ${formatDateTime(data.at)}: ${plural(data.new, "new answer")}.` : "Form not read yet."}
      {timer}
    </span>
  );
}

export function RegistrationsPage() {
  const people = useParticipants();
  const teams = useTeams();
  const quality = useDataQuality();
  const ingest = useIngest();
  const file = useRef<HTMLInputElement>(null);

  const pull = () =>
    ingest.mutate(undefined, {
      onSuccess: (r) => toast.success(ingestMessage(r)),
      onError: (e) => toast.error(e.message),
    });
  const upload = async (f: File | undefined) => {
    if (!f) return;
    const text = await f.text();
    ingest.mutate(text, {
      onSuccess: (r) => toast.success(`${f.name}: ${ingestMessage(r)}`),
      onError: (e) => toast.error(`${f.name}: ${e.message}`),
    });
    if (file.current) file.current.value = "";
  };

  const actions = (
    <>
      <input ref={file} type="file" accept=".csv,text/csv" className="sr-only" aria-label="CSV file" onChange={(e) => void upload(e.target.files?.[0])} />
      <Button variant="outline" onClick={() => file.current?.click()} disabled={ingest.isPending}>
        <Upload /> Upload CSV
      </Button>
      <Button onClick={pull} disabled={ingest.isPending}>
        <RefreshCw className={ingest.isPending ? "animate-spin" : undefined} /> Pull new sign-ups
      </Button>
    </>
  );

  const error = people.error ?? teams.error ?? quality.error;
  const [ps, ts, q] = [people.data, teams.data, quality.data];

  return (
    <>
      <PageHeader
        title="Registrations"
        description={
          <>
            Cleaned sign-ups. Contact details are masked.
            <FormSyncNote />
          </>
        }
        actions={actions}
      />
      <FormSyncError />
      {error ? (
        <ErrorState
          error={error}
          onRetry={() => {
            void people.refetch();
            void teams.refetch();
            void quality.refetch();
          }}
        />
      ) : !ps || !ts || !q ? (
        <Loading rows={8} />
      ) : ps.length === 0 ? (
        <EmptyState title="No sign-ups yet" action={<Button onClick={pull}>Pull new sign-ups</Button>}>
          Pull the rows from the sign-up form, or upload a CSV export.
        </EmptyState>
      ) : (
        <>
          <Funnel q={q} />
          <Tabs defaultValue="participants">
            <TabsList className="mb-4">
              <TabsTrigger value="participants">Participants ({ps.length})</TabsTrigger>
              <TabsTrigger value="teams">Teams ({ts.length})</TabsTrigger>
              <TabsTrigger value="actions">To follow up ({q.action_items.length})</TabsTrigger>
              <TabsTrigger value="quality">Data quality</TabsTrigger>
            </TabsList>
            <TabsContent value="participants">
              <ParticipantsTab people={ps} teams={ts} />
            </TabsContent>
            <TabsContent value="teams">
              <TeamsTab teams={ts} people={ps} />
            </TabsContent>
            <TabsContent value="actions">
              <ActionsTab q={q} />
            </TabsContent>
            <TabsContent value="quality">
              <QualityTab q={q} />
            </TabsContent>
          </Tabs>
        </>
      )}
    </>
  );
}
