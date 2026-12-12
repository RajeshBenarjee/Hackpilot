import { BedDouble, MapPin, Percent, Users, UsersRound } from "lucide-react";
import { useState } from "react";
import { useSummary } from "@/api/queries";
import { BarList, TrendChart } from "@/components/charts";
import { StatCard, StatGrid } from "@/components/kpi";
import { EmptyState, PageHeader, QueryView } from "@/components/page";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatDateTime, formatTime } from "@/lib/utils";

const GENDER: Record<string, string> = { male: "Male", female: "Female", other: "Other", undisclosed: "Not given" };

function Panel({ title, note, children, className }: { title: string; note?: string; children: React.ReactNode; className?: string }) {
  return (
    <Card className={className}>
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          {note && <p className="text-xs text-muted-foreground">{note}</p>}
        </div>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function AnalyticsPage() {
  const summary = useSummary();
  const [view, setView] = useState<"count" | "cumulative">("cumulative");
  return (
    <>
      <PageHeader title="Analytics" description="Who signed up, from where, and what they need. Built from the cleaned registrations." />
      <QueryView query={summary} rows={8}>
        {(s) =>
          s.participants === 0 ? (
            <EmptyState title="No registrations yet">Analytics appear once sign-ups are pulled on the Registrations page.</EmptyState>
          ) : (
            <div className="space-y-5">
              <StatGrid>
                <StatCard label="Participants" value={s.participants} icon={Users} trend={s.registrations_over_time.map((d) => d.cumulative)} />
                <StatCard label="Teams" value={s.teams} icon={UsersRound} hint={`${(s.participants / Math.max(1, s.teams)).toFixed(1)} people per team`} />
                <StatCard label="Colleges" value={s.colleges.length} icon={MapPin} hint={`${s.cities.length} cities, ${s.states.length} states`} />
                <StatCard
                  label="Need a bed"
                  value={s.accommodation.reduce((n, a) => n + a.needs_accommodation, 0)}
                  icon={BedDouble}
                />
                <StatCard label="Clean records" value={`${Math.round(s.data_quality.clean_share * 100)}%`} icon={Percent} tone="success" />
              </StatGrid>

              <Card>
                <CardHeader className="items-center">
                  <div>
                    <CardTitle>Registration trend</CardTitle>
                    <p className="text-xs text-muted-foreground">{s.registrations_over_time.length} days with sign-ups</p>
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
                  <TrendChart
                    data={s.registrations_over_time}
                    x="date"
                    y={view}
                    unit={view === "count" ? "sign-ups" : "in total"}
                    height={240}
                    formatX={(d) => formatDateTime(d).split(",")[0] ?? d}
                  />
                </CardContent>
              </Card>

              <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
                <Panel title="Colleges">
                  <BarList items={s.colleges.map((c) => ({ label: c.value, value: c.count }))} />
                </Panel>
                <Panel title="Cities">
                  <BarList items={s.cities.map((c) => ({ label: c.value, value: c.count }))} />
                </Panel>
                <Panel title="States">
                  <BarList items={s.states.map((c) => ({ label: c.value, value: c.count }))} />
                </Panel>
                <Panel title="Tracks">
                  <BarList items={s.tracks.map((c) => ({ label: c.value, value: c.count }))} tone="cyan" />
                </Panel>
                <Panel title="Skills">
                  <BarList items={s.skills.map((c) => ({ label: c.value, value: c.count }))} tone="cyan" />
                </Panel>
                <Panel title="Where they heard about us" note="From the form's source question or link">
                  <BarList items={s.sources.map((c) => ({ label: c.value, value: c.count }))} />
                </Panel>
                <Panel title="Gender" note="Only as given on the form">
                  <BarList
                    items={s.gender.map((g) => ({
                      label: GENDER[g.gender] ?? g.gender,
                      value: g.count,
                      hint: <span className="ml-1.5 text-xs">({Math.round(g.share * 100)}%)</span>,
                    }))}
                  />
                </Panel>
                <Panel title="Accommodation" note="People who asked for a bed, by gender">
                  <BarList
                    items={s.accommodation
                      .filter((a) => a.needs_accommodation > 0)
                      .map((a) => ({
                        label: GENDER[a.gender] ?? a.gender,
                        value: a.needs_accommodation,
                        hint: <span className="ml-1.5 text-xs">of {a.participants}</span>,
                      }))}
                    empty="Nobody asked for a bed."
                  />
                </Panel>
                <Panel title="Arrivals by station" note="Team members arriving at each station">
                  {s.arrivals.length === 0 ? (
                    <p className="py-6 text-center text-sm text-muted-foreground">No arrival details yet.</p>
                  ) : (
                    <ul className="space-y-3">
                      {[...s.arrivals]
                        .sort((a, b) => b.total - a.total)
                        .map((st) => (
                          <li key={st.station} className="text-[13px]">
                            <div className="flex justify-between gap-2">
                              <span className="truncate">{st.station}</span>
                              <span className="text-muted-foreground tabular-nums">{st.total}</span>
                            </div>
                            <div className="mt-1 flex flex-wrap gap-1">
                              {st.windows.slice(0, 6).map((w) => (
                                <span key={w.start} className="rounded border bg-sidebar px-1.5 py-0.5 text-[11px] text-muted-foreground tabular-nums">
                                  {formatTime(w.start)} · {w.count}
                                </span>
                              ))}
                            </div>
                          </li>
                        ))}
                    </ul>
                  )}
                </Panel>
              </div>
            </div>
          )
        }
      </QueryView>
    </>
  );
}
