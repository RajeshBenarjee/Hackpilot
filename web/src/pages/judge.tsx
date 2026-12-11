import { Check, ChevronLeft, LogOut } from "lucide-react";
import { useState } from "react";
import { Link, Outlet, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import { ApiError } from "@/api/client";
import { type Assignment, type ScoreIn, useMyJudging, useScoreLink, useScoreMyTeam, useSettings, useSubmitScoreLink } from "@/api/queries";
import { type Me, useLogout } from "@/api/session";
import { EmptyState, ErrorState, Loading } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/input";
import { cn, formatTime } from "@/lib/utils";

const CRITERION: Record<string, { label: string; hint: string }> = {
  innovation: { label: "Innovation", hint: "How new is the idea or the approach?" },
  technical: { label: "Technical depth", hint: "How well is it built? Does the demo work?" },
  impact: { label: "Impact", hint: "Would it matter to the people it is for?" },
  presentation: { label: "Presentation", hint: "Was it clear what it does and why?" },
};

function criterionLabel(name: string) {
  return CRITERION[name] ?? { label: name.charAt(0).toUpperCase() + name.slice(1), hint: "" };
}

/** One row of 1-10 buttons per criterion; nothing is sent until every criterion has a mark. */
export function ScoreForm({
  criteria,
  min = 1,
  max = 10,
  pending,
  onSubmit,
}: {
  criteria: string[];
  min?: number;
  max?: number;
  pending: boolean;
  onSubmit: (body: ScoreIn) => void;
}) {
  const [marks, setMarks] = useState<Record<string, number>>({});
  const [comment, setComment] = useState("");
  const values = Array.from({ length: max - min + 1 }, (_, i) => min + i);
  const done = criteria.every((c) => marks[c] !== undefined);
  const average = done ? criteria.reduce((n, c) => n + (marks[c] ?? 0), 0) / criteria.length : null;

  return (
    <form
      className="space-y-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (done) onSubmit({ criteria: marks, comment });
      }}
    >
      {criteria.map((c) => {
        const meta = criterionLabel(c);
        return (
          <fieldset key={c}>
            <legend className="font-medium">{meta.label}</legend>
            {meta.hint && <p className="mb-2 text-sm text-muted-foreground">{meta.hint}</p>}
            <div className="grid grid-cols-5 gap-1.5 sm:grid-cols-10" role="radiogroup" aria-label={meta.label}>
              {values.map((v) => {
                const on = marks[c] === v;
                return (
                  <button
                    key={v}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    aria-label={`${meta.label} ${v}`}
                    onClick={() => setMarks((m) => ({ ...m, [c]: v }))}
                    className={cn(
                      "h-11 rounded-md border text-base font-semibold tabular-nums",
                      on ? "border-rail bg-rail text-white" : "bg-card hover:bg-muted",
                    )}
                  >
                    {v}
                  </button>
                );
              })}
            </div>
          </fieldset>
        );
      })}
      <div className="space-y-1.5">
        <Label htmlFor="comment">Note for the organizers (optional)</Label>
        <Textarea id="comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={500} rows={3} />
      </div>
      <div className="sticky bottom-0 -mx-4 border-t bg-background/95 px-4 py-3 backdrop-blur sm:static sm:mx-0 sm:border-0 sm:bg-transparent sm:p-0">
        <p className="mb-2 text-sm text-muted-foreground">
          {done ? `Average ${average?.toFixed(2)}. You cannot change a score after sending it.` : "Give every criterion a mark to send the score."}
        </p>
        <Button type="submit" className="h-11 w-full sm:w-auto" disabled={!done || pending}>
          <Check /> {pending ? "Sending…" : "Send score"}
        </Button>
      </div>
    </form>
  );
}

function TeamHeading({ a }: { a: Pick<Assignment, "team_name" | "track" | "room" | "start" | "end"> }) {
  return (
    <div className="mb-6">
      <h1>{a.team_name}</h1>
      <p className="text-sm text-muted-foreground">
        {[a.track, a.room, a.start && `${formatTime(a.start)}–${formatTime(a.end)}`].filter(Boolean).join(", ")}
      </p>
    </div>
  );
}

/** The judge's own frame: no sidebar, built for a phone in one hand. */
export function JudgeLayout({ me }: { me: Me }) {
  const settings = useSettings();
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className="min-h-svh">
      <header className="sticky top-0 z-10 bg-rail text-white">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{settings.data?.event_name ?? "HackPilot"}</p>
            <p className="truncate text-xs text-white/70">{me.name}</p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="text-white hover:bg-white/10 hover:text-white"
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
          >
            <LogOut /> Sign out
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-2xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}

export function JudgeHomePage() {
  const mine = useMyJudging();
  if (mine.error) return <ErrorState error={mine.error} onRetry={() => void mine.refetch()} />;
  if (!mine.data) return <Loading rows={5} />;
  const list = mine.data.assignments;
  const left = list.filter((a) => !a.submitted).length;
  return (
    <>
      <h1>Your teams</h1>
      <p className="mb-5 text-sm text-muted-foreground">
        {list.length === 0 ? "" : left === 0 ? "All scores sent. Thank you." : `${left} of ${list.length} still to score, in presentation order.`}
      </p>
      {list.length === 0 ? (
        <EmptyState title="No teams yet">Your teams and times appear here once the judging schedule is approved.</EmptyState>
      ) : (
        <ol className="divide-y rounded-lg border bg-card">
          {list.map((a) => (
            <li key={a.team_id}>
              <Link
                to={a.submitted ? "#" : `/judge/teams/${a.team_id}`}
                aria-disabled={a.submitted}
                onClick={(e) => a.submitted && e.preventDefault()}
                className={cn("flex items-center gap-4 px-4 py-3", !a.submitted && "hover:bg-muted/60")}
              >
                <div className="w-16 shrink-0">
                  <p className="text-lg font-semibold tabular-nums">{a.start ? formatTime(a.start).replace(/ ?[ap]m$/i, "") : "–"}</p>
                  <p className="text-xs text-muted-foreground">{a.room}</p>
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{a.team_name}</p>
                  <p className="truncate text-sm text-muted-foreground">{a.track}</p>
                </div>
                {a.submitted ? (
                  <Badge tone="confirmed">
                    <Check className="size-3" /> {a.total?.toFixed(2)}
                  </Badge>
                ) : (
                  <span className="text-sm font-medium text-primary">Score</span>
                )}
              </Link>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}

export function JudgeTeamPage() {
  const { teamId = "" } = useParams();
  const mine = useMyJudging();
  const score = useScoreMyTeam();
  const navigate = useNavigate();
  if (mine.error) return <ErrorState error={mine.error} onRetry={() => void mine.refetch()} />;
  if (!mine.data) return <Loading rows={6} />;
  const a = mine.data.assignments.find((x) => x.team_id === teamId);
  const back = (
    <Link to="/judge" className="mb-4 inline-flex items-center gap-1 text-sm text-primary">
      <ChevronLeft className="size-4" /> Your teams
    </Link>
  );
  if (!a) return <>{back}<EmptyState title="Not on your panel">This team is not one of yours. Pick a team from your list.</EmptyState></>;
  if (a.submitted)
    return (
      <>
        {back}
        <TeamHeading a={a} />
        <p>You scored this team ({a.total?.toFixed(2)}). Ask an organizer if it needs correcting.</p>
      </>
    );
  return (
    <>
      {back}
      <TeamHeading a={a} />
      <ScoreForm
        criteria={a.criteria}
        min={mine.data.score_min}
        max={mine.data.score_max}
        pending={score.isPending}
        onSubmit={(body) =>
          score.mutate(
            { teamId, body },
            {
              onSuccess: (r) => {
                toast.success(`Score sent for ${a.team_name} (${r.total.toFixed(2)}).`);
                navigate("/judge");
              },
              onError: (e) => toast.error(e.message),
            },
          )
        }
      />
    </>
  );
}

/** Opened from the emailed one-time link; no account needed. */
export function ScoreLinkPage() {
  const { token = "" } = useParams();
  const link = useScoreLink(token);
  const submit = useSubmitScoreLink(token);
  const frame = (body: React.ReactNode) => (
    <div className="min-h-svh">
      <header className="bg-rail px-4 py-3 text-sm font-semibold text-white">HackPilot judging</header>
      <main className="mx-auto max-w-2xl px-4 py-6">{body}</main>
    </div>
  );
  if (submit.data)
    return frame(
      <div className="py-10 text-center">
        <h1>Thank you</h1>
        <p className="mt-2 text-muted-foreground">Your score for {link.data?.team_name} ({submit.data.total.toFixed(2)}) was recorded. You can close this page.</p>
      </div>,
    );
  if (link.error)
    return frame(
      link.error instanceof ApiError && link.error.status === 410 ? (
        <EmptyState title="This link cannot be used">{link.error.message}</EmptyState>
      ) : (
        <ErrorState error={link.error} onRetry={() => void link.refetch()} />
      ),
    );
  if (!link.data) return frame(<Loading rows={6} />);
  return frame(
    <>
      <p className="mb-1 text-sm text-muted-foreground">Scoring as {link.data.judge}</p>
      <TeamHeading a={link.data} />
      <ScoreForm criteria={link.data.criteria} min={link.data.score_min} max={link.data.score_max} pending={submit.isPending} onSubmit={(body) => submit.mutate(body, { onError: (e) => toast.error(e.message) })} />
    </>,
  );
}
