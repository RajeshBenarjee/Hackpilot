import { Award, Download, FileDown, FileText, Mail, MessageSquareText, Smile, ThumbsDown, ThumbsUp, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import { API_BASE } from "@/api/client";
import {
  type FeedbackAnalysis,
  useBuildReport,
  useFeedback,
  useParticipants,
  usePropose,
  useProposals,
  useRenderCertificates,
  useReport,
  useTeams,
} from "@/api/queries";
import { NotConnected, StatCard, StatGrid } from "@/components/kpi";
import { Markdown } from "@/components/markdown";
import { EmptyState, PageHeader, QueryView } from "@/components/page";
import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { formatDateTime, plural } from "@/lib/utils";

/** Asks before running a POST that only creates a proposal (nothing is sent yet). */
function ConfirmButton({
  label,
  title,
  effect,
  onConfirm,
  busy,
  variant = "default",
  icon,
}: {
  label: string;
  title: string;
  effect: string;
  onConfirm: () => void;
  busy: boolean;
  variant?: "default" | "outline" | "destructive";
  icon?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant={variant} onClick={() => setOpen(true)} disabled={busy}>
        {icon} {label}
      </Button>
      {open && (
        <Dialog open onOpenChange={setOpen}>
          <DialogContent className="sm:max-w-md">
            <DialogHeader>
              <DialogTitle>{title}</DialogTitle>
              <DialogDescription>{effect}</DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="ghost" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button
                variant={variant === "destructive" ? "destructive" : "default"}
                onClick={() => {
                  setOpen(false);
                  onConfirm();
                }}
              >
                {label}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}

function proposedToast(p: { title: string; status: string; summary?: string } | null) {
  if (!p) toast.info("Nothing to propose right now.");
  else if (p.status === "PENDING") toast.success(`${p.title} is waiting in Approvals.`, { description: p.summary });
  else toast.success(`${p.title}: ${p.status.toLowerCase()}.`);
}

/* ------------------------------------------------------------ Feedback */

const TONE_LABEL: Record<string, string> = { positive: "Positive", mixed: "Mixed", negative: "Negative", blank: "No comment" };
const TONE_COLOR: Record<string, string> = { positive: "bg-confirmed", mixed: "bg-amber", negative: "bg-escalated", blank: "bg-[#56627d]" };

function Sentiment({ tones }: { tones: Record<string, number> }) {
  const entries = Object.entries(tones).filter(([, n]) => n > 0);
  const total = entries.reduce((n, [, v]) => n + v, 0);
  if (!total) return <p className="text-sm text-muted-foreground">No comments to read yet.</p>;
  return (
    <div>
      <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {entries.map(([k, v]) => (
          <span key={k} className={TONE_COLOR[k] ?? "bg-violet"} style={{ width: `${(v / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-3 grid grid-cols-2 gap-2 text-[13px]">
        {entries.map(([k, v]) => (
          <li key={k} className="flex items-center gap-2">
            <span className={`size-2 rounded-full ${TONE_COLOR[k] ?? "bg-violet"}`} />
            {TONE_LABEL[k] ?? k}
            <span className="ml-auto text-muted-foreground tabular-nums">
              {v} ({Math.round((v / total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Themes({ themes }: { themes: FeedbackAnalysis["themes"] }) {
  if (!themes.length) return <p className="text-sm text-muted-foreground">No themes found yet.</p>;
  const max = Math.max(...themes.map((t) => Math.max(t.praised, t.criticised)), 1);
  return (
    <ul className="space-y-2.5">
      {[...themes]
        .sort((a, b) => b.praised + b.criticised - (a.praised + a.criticised))
        .map((t) => (
          <li key={t.name} className="grid grid-cols-[1fr_9.5rem_1fr] items-center gap-2 text-[13px]">
            <span className="flex justify-end" title={`${t.criticised} critical mentions`}>
              <span className="h-2 rounded-l-full bg-escalated/80" style={{ width: `${(t.criticised / max) * 100}%` }} />
            </span>
            <span className="truncate text-center capitalize">{t.name}</span>
            <span title={`${t.praised} positive mentions`}>
              <span className="block h-2 rounded-r-full bg-confirmed/80" style={{ width: `${(t.praised / max) * 100}%` }} />
            </span>
          </li>
        ))}
      <li className="grid grid-cols-[1fr_9.5rem_1fr] pt-1 text-[11px] text-muted-foreground">
        <span className="text-right">criticised</span>
        <span />
        <span>praised</span>
      </li>
    </ul>
  );
}

export function FeedbackPage() {
  const feedback = useFeedback();
  const reminders = usePropose("/postevent/feedback/reminders");
  return (
    <>
      <PageHeader
        title="Feedback"
        description="What participants said after the event: scores, tone and recurring themes."
        actions={
          <ConfirmButton
            label="Propose reminders"
            title="Remind people who have not answered"
            effect="Creates a proposal to email a reminder to everyone who has not given feedback. Nothing is sent until you approve it."
            busy={reminders.isPending}
            variant="outline"
            icon={<Mail />}
            onConfirm={() => reminders.mutate(undefined, { onSuccess: proposedToast, onError: (e) => toast.error(e.message) })}
          />
        }
      />
      <QueryView query={feedback} rows={8}>
        {(f) => (
          <div className="space-y-5">
            <StatGrid>
              <StatCard label="Response rate" value={`${Math.round(f.response_rate * 100)}%`} icon={Users} hint={`${f.responses} of ${f.invited} invited`} />
              <StatCard label="Participant satisfaction" value={f.average_rating === null ? "–" : `${f.average_rating.toFixed(1)}/5`} icon={Smile} hint="average rating" />
              <StatCard
                label="NPS"
                value={f.nps === null ? "–" : f.nps > 0 ? `+${f.nps}` : f.nps}
                icon={ThumbsUp}
                tone={f.nps === null ? undefined : f.nps >= 30 ? "success" : f.nps < 0 ? "error" : "warning"}
                hint="promoters minus detractors"
              />
              <StatCard label="Promoters" value={f.promoters} icon={ThumbsUp} hint={`${f.passives} passive`} />
              <StatCard label="Detractors" value={f.detractors} icon={ThumbsDown} tone={f.detractors ? "warning" : undefined} />
            </StatGrid>
            {f.responses === 0 ? (
              <EmptyState title="No feedback yet">
                Responses from the feedback form appear here after the event. Send the form with the certificates, then remind people who
                have not answered.
              </EmptyState>
            ) : (
              <div className="grid gap-5 lg:grid-cols-12">
                <Card className="lg:col-span-7">
                  <CardHeader>
                    <div>
                      <CardTitle>Summary and recommendations</CardTitle>
                      <p className="text-xs text-muted-foreground">
                        {f.summary_source === "llm" ? "Written by the LLM from the responses" : "Written from rules over the responses"}
                      </p>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <p className="text-[13px] leading-relaxed whitespace-pre-wrap text-[#c9cfdc]">{f.summary || "No summary yet."}</p>
                  </CardContent>
                </Card>
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle>Sentiment</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <Sentiment tones={f.tones} />
                  </CardContent>
                </Card>
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle>Themes</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <Themes themes={f.themes} />
                  </CardContent>
                </Card>
                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle>In their words</CardTitle>
                  </CardHeader>
                  <CardContent className="grid gap-5 sm:grid-cols-2">
                    {(
                      [
                        ["Praise", f.praise, "text-[#4ade80]"],
                        ["Frequently mentioned issues", f.complaints, "text-[#f87171]"],
                      ] as const
                    ).map(([title, quotes, color]) => (
                      <div key={title}>
                        <p className={`mb-2 text-xs font-medium ${color}`}>{title}</p>
                        {quotes.length === 0 ? (
                          <p className="text-[13px] text-muted-foreground">None.</p>
                        ) : (
                          <ul className="space-y-2">
                            {quotes.slice(0, 6).map((q) => (
                              <li key={q} className="border-l-2 pl-3 text-[13px] text-[#c9cfdc]">
                                {q}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>
              </div>
            )}
            <NotConnected>
              Judge and volunteer feedback, and a table of individual responses, need backend support. The analysis above covers the
              participant feedback form.
            </NotConnected>
          </div>
        )}
      </QueryView>
    </>
  );
}

/* -------------------------------------------------------- Certificates */

export function CertificatesPage() {
  const render = useRenderCertificates();
  const send = usePropose("/postevent/certificates/send");
  const proposals = useProposals();
  const people = useParticipants();
  const sent = (proposals.data ?? []).filter((p) => p.kind === "postevent.certificates");
  const files = render.data?.files ?? [];
  return (
    <>
      <PageHeader
        title="Certificates"
        description="Participation and winner certificates as PDFs, emailed with a thank-you once you approve."
        actions={
          <>
            <Button
              variant="outline"
              onClick={() =>
                render.mutate(undefined, {
                  onSuccess: (r) => toast.success(`${plural(r.rendered, "certificate")} rendered, ${r.achievement} for winners.`),
                  onError: (e) => toast.error(e.message),
                })
              }
              disabled={render.isPending}
            >
              <FileDown /> {render.isPending ? "Rendering…" : "Render PDFs"}
            </Button>
            <ConfirmButton
              label="Propose sending"
              title="Send certificates and thank-you emails"
              effect="Creates a proposal to email every participant their certificate and the feedback form. Nothing is sent until you approve it in Approvals."
              busy={send.isPending}
              icon={<Mail />}
              onConfirm={() => send.mutate(undefined, { onSuccess: proposedToast, onError: (e) => toast.error(e.message) })}
            />
          </>
        }
      />
      <StatGrid className="mb-5 xl:grid-cols-4">
        <StatCard label="Participants" value={people.data?.length ?? "–"} icon={Users} hint="one certificate each" loading={people.isPending} />
        <StatCard label="Rendered" value={render.data ? render.data.rendered : "–"} icon={FileText} hint={render.data ? "this session" : "click Render PDFs"} />
        <StatCard label="Winner certificates" value={render.data ? render.data.achievement : "–"} icon={Award} hint="from published results" />
        <StatCard
          label="Delivery"
          value={sent.some((p) => p.status === "EXECUTED") ? "Sent" : sent.some((p) => p.status === "PENDING") ? "Waiting" : "Not sent"}
          icon={Mail}
          tone={sent.some((p) => p.status === "EXECUTED") ? "success" : undefined}
        />
      </StatGrid>

      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <div>
              <CardTitle>Preview</CardTitle>
              <p className="text-xs text-muted-foreground">Open any rendered PDF</p>
            </div>
          </CardHeader>
          <CardContent>
            {files.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">Render the PDFs to preview them here.</p>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {files.slice(0, 12).map((f) => {
                  const id = f.split("/").pop() ?? f;
                  const name = people.data?.find((p) => p.id === id)?.name ?? id;
                  return (
                    <li key={f}>
                      <a
                        href={`${API_BASE}${f}`}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-center gap-2 rounded-lg border bg-sidebar px-3 py-2 text-[13px] hover:border-[#3a4766]"
                      >
                        <Award className="size-4 text-[#a78bfa]" />
                        <span className="truncate">{name}</span>
                        <Download className="ml-auto size-3.5 text-muted-foreground" />
                      </a>
                    </li>
                  );
                })}
                {files.length > 12 && <li className="text-xs text-muted-foreground">and {files.length - 12} more</li>}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card className="lg:col-span-5">
          <CardHeader>
            <div>
              <CardTitle>Delivery status</CardTitle>
              <p className="text-xs text-muted-foreground">Each send request and its outcome</p>
            </div>
          </CardHeader>
          <CardContent>
            {sent.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">No certificates proposed yet.</p>
            ) : (
              <ul className="divide-y">
                {sent.map((p) => (
                  <li key={p.id} className="flex items-start justify-between gap-3 py-2.5 text-[13px]">
                    <div className="min-w-0">
                      <p className="font-medium">{p.title}</p>
                      <p className="text-xs text-muted-foreground">{p.result || p.error || `Proposed ${formatDateTime(p.created_at)}`}</p>
                    </div>
                    <StatusBadge status={p.status} />
                  </li>
                ))}
              </ul>
            )}
            {sent.some((p) => p.status === "PENDING") && (
              <Button size="sm" className="mt-3" asChild>
                <Link to="/approvals">Review in Approvals</Link>
              </Button>
            )}
          </CardContent>
        </Card>
      </div>
      <NotConnected className="mt-5">
        Judge and volunteer certificates, and choosing a template, need backend support. Participation and winner certificates use the
        server's built-in template.
      </NotConnected>
    </>
  );
}

/* ------------------------------------------------------------- Reports */

function downloadText(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  URL.revokeObjectURL(url);
}

function csv(rows: Record<string, unknown>[]): string {
  if (!rows.length) return "";
  const keys = Object.keys(rows[0] ?? {});
  const cell = (v: unknown) => {
    const t = Array.isArray(v) ? v.join("; ") : String(v ?? "");
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  return `${[keys.join(","), ...rows.map((r) => keys.map((k) => cell(r[k])).join(","))].join("\n")}\n`;
}

export function ReportsPage() {
  const report = useReport();
  const build = useBuildReport();
  const purge = usePropose("/postevent/purge");
  const people = useParticipants();
  const teams = useTeams();
  return (
    <>
      <PageHeader
        title="Reports"
        description="The final event report: registrations, arrivals, approved actions, results and feedback."
        actions={
          <>
            <Button
              variant="outline"
              disabled={!report.data}
              onClick={() => report.data && downloadText("hackpilot-report.md", report.data, "text/markdown")}
            >
              <Download /> Markdown
            </Button>
            <Button
              onClick={() =>
                build.mutate(undefined, {
                  onSuccess: (r) => toast.success("Report saved on the server.", { description: r.pdf }),
                  onError: (e) => toast.error(e.message),
                })
              }
              disabled={build.isPending}
            >
              <FileText /> {build.isPending ? "Building…" : "Build PDF"}
            </Button>
          </>
        }
      />
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardContent className="pt-5">
            <QueryView query={report} rows={10}>
              {(text) => (text.trim() ? <Markdown text={text} /> : <EmptyState title="No report yet" />)}
            </QueryView>
          </CardContent>
        </Card>
        <div className="space-y-5 lg:col-span-4">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Data exports</CardTitle>
                <p className="text-xs text-muted-foreground">CSV, contact details masked</p>
              </div>
            </CardHeader>
            <CardContent className="space-y-2">
              <Button
                variant="outline"
                className="w-full justify-start"
                disabled={!people.data}
                onClick={() => people.data && downloadText("participants.csv", csv(people.data as unknown as Record<string, unknown>[]), "text/csv")}
              >
                <Users /> Participants
                <Badge className="ml-auto">{people.data?.length ?? "…"}</Badge>
              </Button>
              <Button
                variant="outline"
                className="w-full justify-start"
                disabled={!teams.data}
                onClick={() => teams.data && downloadText("teams.csv", csv(teams.data as unknown as Record<string, unknown>[]), "text/csv")}
              >
                <MessageSquareText /> Teams
                <Badge className="ml-auto">{teams.data?.length ?? "…"}</Badge>
              </Button>
              {build.data && (
                <p className="pt-1 text-xs text-muted-foreground">
                  PDF saved on the server: <span className="break-all">{build.data.pdf}</span>
                </p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Privacy clean-up</CardTitle>
                <p className="text-xs text-muted-foreground">After the event</p>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-[13px] text-muted-foreground">
              <p>Delete the raw form rows (names, phones, emails as typed). Participants and Teams stay for the report.</p>
              <ConfirmButton
                label="Propose purge"
                title="Purge raw registrations"
                effect="Creates a proposal to delete the raw registration rows. Nothing is deleted until you approve it, and registration closes after."
                busy={purge.isPending}
                variant="destructive"
                icon={<Trash2 />}
                onConfirm={() => purge.mutate(undefined, { onSuccess: proposedToast, onError: (e) => toast.error(e.message) })}
              />
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
