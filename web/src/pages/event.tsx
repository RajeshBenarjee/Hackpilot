import { BedDouble, CalendarDays, CheckCircle2, Circle, Gavel, Megaphone, Plus, Users, XCircle } from "lucide-react";
import { useMemo } from "react";
import { usePanels, usePosts, useRooms, useSettings, useSummary } from "@/api/queries";
import { NotConnected, StatCard, StatGrid } from "@/components/kpi";
import { PageHeader, QueryView } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { eventClock, parseEventDates } from "@/lib/event";
import { cn, formatDateTime } from "@/lib/utils";

interface Milestone {
  at: Date;
  title: string;
  detail: string;
}

function useTimeline(): Milestone[] {
  const settings = useSettings();
  const summary = useSummary();
  const posts = usePosts();
  const panels = usePanels();
  return useMemo(() => {
    const out: Milestone[] = [];
    const byPhase = new Map<string, string[]>();
    for (const p of posts.data ?? []) if (p.publish_at) byPhase.set(p.phase, [...(byPhase.get(p.phase) ?? []), p.publish_at]);
    for (const [phase, times] of byPhase) {
      const first = [...times].sort()[0];
      if (first) out.push({ at: new Date(first), title: `Promotion: ${phase}`, detail: `${times.length} posts` });
    }
    const days = summary.data?.registrations_over_time ?? [];
    if (days[0]) out.push({ at: new Date(days[0].date), title: "First sign-up", detail: "Registration opened" });
    const last = days.at(-1);
    if (last && days.length > 1) out.push({ at: new Date(last.date), title: "Latest sign-ups", detail: `${last.cumulative} in total` });
    const dates = parseEventDates(settings.data?.event_dates);
    if (dates) {
      out.push({ at: dates.start, title: "Event starts", detail: settings.data?.event_dates ?? "" });
      out.push({ at: dates.end, title: "Event ends", detail: "Feedback and certificates follow" });
    }
    const slots = (panels.data?.approved ? panels.data.panels : []).flatMap((p) => p.slots.map((s) => s.start)).sort();
    if (slots[0]) out.push({ at: new Date(slots[0]), title: "Judging begins", detail: `${slots.length} pitches planned` });
    return out.filter((m) => !Number.isNaN(m.at.getTime())).sort((a, b) => a.at.getTime() - b.at.getTime());
  }, [settings.data, summary.data, posts.data, panels.data]);
}

function Flag({ on, label }: { on: boolean; label: string }) {
  return (
    <li className="flex items-center gap-2 text-[13px]">
      {on ? <CheckCircle2 className="size-4 text-confirmed" /> : <XCircle className="size-4 text-muted-foreground" />}
      <span className={cn(!on && "text-muted-foreground")}>{label}</span>
    </li>
  );
}

export function EventPage() {
  const settings = useSettings();
  const summary = useSummary();
  const rooms = useRooms();
  const timeline = useTimeline();
  const now = new Date();
  return (
    <>
      <PageHeader
        title="Event"
        description="The hackathon this HackPilot runs. Details come from the server's settings and live data."
        actions={
          <Button variant="outline" disabled title="Needs backend support for more than one event">
            <Plus /> New hackathon
          </Button>
        }
      />
      <QueryView query={settings} rows={6}>
        {(s) => {
          const clock = eventClock(s.event_dates);
          return (
            <div className="space-y-5">
              <Card className="overflow-hidden">
                <div className="flex flex-wrap items-center gap-6 border-b bg-[radial-gradient(ellipse_at_top_left,rgba(139,92,246,0.16),transparent_60%)] px-6 py-6">
                  <div className="min-w-0 flex-1">
                    <div className="mb-2 flex flex-wrap gap-2">
                      <Badge tone={s.mode === "live" ? "confirmed" : "amber"}>{s.mode === "live" ? "Live" : "Demo data"}</Badge>
                      {clock && <Badge tone="rail">{clock.phase}</Badge>}
                    </div>
                    <h2 className="text-xl font-semibold tracking-tight">{s.event_name}</h2>
                    <p className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
                      <CalendarDays className="size-4" /> {s.event_dates}
                    </p>
                  </div>
                  {clock && (
                    <div className="text-right">
                      <p className="text-2xl font-semibold tabular-nums">{clock.label}</p>
                      <p className="text-xs text-muted-foreground">{clock.phase}</p>
                    </div>
                  )}
                </div>
                <CardContent className="pt-5">
                  <StatGrid className="xl:grid-cols-4">
                    <StatCard label="Participants" value={summary.data?.participants ?? "–"} icon={Users} hint={`${summary.data?.teams ?? 0} teams`} />
                    <StatCard label="Tracks" value={summary.data?.tracks.length ?? "–"} icon={Gavel} hint={summary.data?.tracks.map((t) => t.value).join(", ") || "none yet"} />
                    <StatCard
                      label="Bed capacity"
                      value={rooms.data?.beds ?? "–"}
                      icon={BedDouble}
                      hint={rooms.data ? `${rooms.data.rooms.length} rooms` : "loading"}
                    />
                    <StatCard label="Judging rooms" value={s.judging_rooms.length} icon={Megaphone} hint={`${s.judges_per_room} judges per room`} />
                  </StatGrid>
                </CardContent>
              </Card>

              <div className="grid gap-5 lg:grid-cols-12">
                <Card className="lg:col-span-7">
                  <CardHeader>
                    <div>
                      <CardTitle>Timeline</CardTitle>
                      <p className="text-xs text-muted-foreground">From posts, sign-ups, the event dates and judging slots</p>
                    </div>
                  </CardHeader>
                  <CardContent>
                    {timeline.length === 0 ? (
                      <p className="py-8 text-center text-sm text-muted-foreground">No dates yet.</p>
                    ) : (
                      <ol className="relative space-y-4 before:absolute before:top-1.5 before:bottom-1.5 before:left-[7px] before:w-px before:bg-border">
                        {timeline.map((m) => {
                          const past = m.at < now;
                          return (
                            <li key={`${m.title}-${m.at.toISOString()}`} className="relative flex gap-3">
                              {past ? (
                                <CheckCircle2 className="relative z-10 size-[15px] shrink-0 rounded-full bg-card text-confirmed" />
                              ) : (
                                <Circle className="relative z-10 size-[15px] shrink-0 rounded-full bg-card text-[#a78bfa]" />
                              )}
                              <div className="-mt-0.5 min-w-0 flex-1">
                                <div className="flex justify-between gap-3">
                                  <p className={cn("text-[13px] font-medium", past && "text-muted-foreground")}>{m.title}</p>
                                  <time className="shrink-0 text-xs text-muted-foreground">{formatDateTime(m.at.toISOString()).split(",")[0]}</time>
                                </div>
                                <p className="text-xs text-muted-foreground">{m.detail}</p>
                              </div>
                            </li>
                          );
                        })}
                      </ol>
                    )}
                  </CardContent>
                </Card>

                <Card className="lg:col-span-5">
                  <CardHeader>
                    <div>
                      <CardTitle>Setup</CardTitle>
                      <p className="text-xs text-muted-foreground">Read-only; set in .env on the server</p>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <ul className="space-y-2">
                      <Flag on={s.google_sheet} label="Google Sheet connected" />
                      <Flag on={s.email === "smtp"} label={s.email === "smtp" ? "Email sending (SMTP)" : "Email to a local outbox (demo)"} />
                      <Flag on={s.telegram} label="Telegram bot" />
                      <Flag on={s.llm} label="LLM for AI-written text" />
                      <Flag on={s.sign_in} label="Portal sign-in" />
                      <Flag on={!s.auto_approve} label="Approval required before actions" />
                    </ul>
                    <dl className="grid grid-cols-[9rem_1fr] gap-y-1.5 border-t pt-4 text-[13px]">
                      <dt className="text-muted-foreground">Arrival calls</dt>
                      <dd className="capitalize">{s.call_channel.replace(/_/g, " ")}</dd>
                      <dt className="text-muted-foreground">Judging criterion</dt>
                      <dd>{s.judging_main_criterion || "–"}</dd>
                      <dt className="text-muted-foreground">Judging rooms</dt>
                      <dd>{s.judging_rooms.join(", ") || "–"}</dd>
                      <dt className="text-muted-foreground">Portal address</dt>
                      <dd className="truncate">{s.web_base_url || "–"}</dd>
                    </dl>
                  </CardContent>
                </Card>
              </div>
              <NotConnected>
                Creating, editing and switching between several hackathons needs backend support. This installation runs one event; its
                name and dates come from EVENT_NAME and EVENT_DATES in .env, and venue, tracks and deadlines from the promotion plan.
              </NotConnected>
            </div>
          );
        }}
      </QueryView>
    </>
  );
}
