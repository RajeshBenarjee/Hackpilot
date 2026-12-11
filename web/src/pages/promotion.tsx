import { CalendarPlus, Megaphone, Send } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { API_BASE, type Schemas } from "@/api/client";
import {
  type EventIn,
  type Post,
  useCreatePlan,
  usePerformance,
  usePosts,
  usePublishNow,
  useSettings,
  useSignupsOverTime,
  useStrategyReview,
} from "@/api/queries";
import { EmptyState, ErrorState, Loading, PageHeader } from "@/components/page";
import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatDateTime, plural } from "@/lib/utils";

/** One validated chart hue (dataviz reference slot 1); rail navy is too dark for marks. */
const MARK = "#257de0";
const INK = "#5b6576";

const CHANNEL: Record<string, string> = {
  instagram: "Instagram",
  linkedin: "LinkedIn",
  telegram: "Telegram",
  whatsapp: "WhatsApp",
  email: "Email",
};
const PHASE: Record<string, string> = { teaser: "Teaser", launch: "Launch", reminder: "Reminder", last_call: "Last call" };
const channelName = (c: string) => CHANNEL[c] ?? c.charAt(0).toUpperCase() + c.slice(1);

function ChartTooltip({ active, payload, label, unit }: { active?: boolean; payload?: { value?: number | string }[]; label?: string | number; unit: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-card px-3 py-2 text-sm shadow-sm">
      <p className="font-medium">{label}</p>
      <p className="tabular-nums text-muted-foreground">
        {payload[0]?.value} {unit}
      </p>
    </div>
  );
}

function SourcesChart({ rows }: { rows: Schemas["PerformanceRow"][] }) {
  const data = [...rows].sort((a, b) => b.signups - a.signups).map((r) => ({ ...r, name: channelName(r.channel) }));
  return (
    <Card>
      <CardHeader className="flex-col gap-1">
        <CardTitle>Sign-ups by source</CardTitle>
        <p className="text-sm text-muted-foreground">Where participants said they heard about the event, with posts published there.</p>
      </CardHeader>
      <CardContent>
        <div className="h-64" role="img" aria-label="Bar chart of sign-ups by source">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }} barCategoryGap={6}>
              <CartesianGrid horizontal={false} stroke="#e7e9ee" />
              <XAxis type="number" allowDecimals={false} tick={{ fill: INK, fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={84} tick={{ fill: INK, fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: "#f1f3f6" }} content={<ChartTooltip unit="sign-ups" />} />
              <Bar dataKey="signups" fill={MARK} radius={[0, 4, 4, 0]} maxBarSize={18} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-primary">Show as table</summary>
          <table className="mt-2 w-full text-left">
            <thead className="text-muted-foreground">
              <tr>
                <th className="py-1 font-medium">Source</th>
                <th className="py-1 text-right font-medium">Sign-ups</th>
                <th className="py-1 text-right font-medium">Posts</th>
                <th className="py-1 text-right font-medium">Per post</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {data.map((r) => (
                <tr key={r.channel} className="border-t">
                  <td className="py-1">{r.name}</td>
                  <td className="py-1 text-right">{r.signups}</td>
                  <td className="py-1 text-right">{r.posts}</td>
                  <td className="py-1 text-right">{r.signups_per_post ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </CardContent>
    </Card>
  );
}

function OverTimeChart({ days }: { days: Schemas["DayCount"][] }) {
  const data = days.map((d) => ({ ...d, day: new Date(`${d.date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) }));
  const total = days.at(-1)?.cumulative ?? 0;
  return (
    <Card>
      <CardHeader className="flex-col gap-1">
        <CardTitle>Sign-ups over time</CardTitle>
        <p className="text-sm text-muted-foreground">Running total, {plural(total, "sign-up")} so far.</p>
      </CardHeader>
      <CardContent>
        <div className="h-64" role="img" aria-label="Line chart of total sign-ups by day">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ left: 0, right: 16, top: 8 }}>
              <CartesianGrid vertical={false} stroke="#e7e9ee" />
              <XAxis dataKey="day" tick={{ fill: INK, fontSize: 12 }} axisLine={false} tickLine={false} minTickGap={24} />
              <YAxis allowDecimals={false} width={36} tick={{ fill: INK, fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ stroke: "#c9ced8" }} content={<ChartTooltip unit="in total" />} />
              <Line type="monotone" dataKey="cumulative" stroke={MARK} strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}

function PostCard({ post, onPreview }: { post: Post; onPreview: () => void }) {
  const publish = usePublishNow();
  return (
    <li className="grid gap-4 rounded-lg border bg-card p-4 sm:grid-cols-[1fr_auto]">
      <div className="min-w-0 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium tabular-nums">{formatDateTime(post.publish_at)}</span>
          <Badge tone="outline">{channelName(post.channel)}</Badge>
          <StatusBadge status={post.status} />
        </div>
        <p className="font-semibold">{post.subject || post.title}</p>
        <p className="line-clamp-3 text-sm whitespace-pre-line text-muted-foreground">{post.text}</p>
        {post.error && <p className="text-sm text-escalated">{post.error}</p>}
        <div className="flex flex-wrap gap-2 pt-1">
          <Button size="sm" variant="ghost" onClick={onPreview}>
            Preview
          </Button>
          {post.status === "PROPOSED" && (
            <Button size="sm" variant="outline" asChild>
              <Link to="/approvals">Review in Approvals</Link>
            </Button>
          )}
          {post.status === "SCHEDULED" && (
            <Button
              size="sm"
              variant="outline"
              disabled={publish.isPending}
              onClick={() =>
                publish.mutate(post.post_id, {
                  onSuccess: (p) => toast.success(p.status === "PUBLISHED" ? `Published on ${channelName(p.channel)}.` : `Status: ${p.status}`),
                  onError: (e) => toast.error(e.message),
                })
              }
            >
              <Send /> Publish now
            </Button>
          )}
        </div>
      </div>
      {post.poster && (
        <button type="button" onClick={onPreview} className="justify-self-start overflow-hidden rounded-md border sm:justify-self-end">
          <img src={`${API_BASE}${post.poster}`} alt={`Poster for ${post.title}`} className="h-32 w-32 object-contain" loading="lazy" />
        </button>
      )}
    </li>
  );
}

function PreviewDialog({ post, onClose }: { post: Post; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{post.subject || post.title}</DialogTitle>
          <DialogDescription>
            {channelName(post.channel)}, {PHASE[post.phase] ?? post.phase}, {formatDateTime(post.publish_at)}
          </DialogDescription>
        </DialogHeader>
        <div className="grid max-h-[65vh] gap-4 overflow-y-auto sm:grid-cols-[1fr_auto]">
          <p className="text-sm whitespace-pre-line">{post.text}</p>
          {post.poster && <img src={`${API_BASE}${post.poster}`} alt={`Poster for ${post.title}`} className="w-full max-w-64 rounded-md border" />}
        </div>
        {post.link && (
          <p className="text-sm text-muted-foreground">
            Link in post: <span className="break-all">{post.link}</span>
          </p>
        )}
        {post.receipt && <p className="text-sm text-muted-foreground">Delivery: {post.receipt}</p>}
      </DialogContent>
    </Dialog>
  );
}

function PlanDialog({ onClose }: { onClose: () => void }) {
  const settings = useSettings();
  const create = useCreatePlan();
  const [form, setForm] = useState({
    name: settings.data?.event_name ?? "",
    start_date: "",
    end_date: "",
    venue: "",
    city: "Hyderabad",
    registration_deadline: "",
    audience: "college students",
    tracks: "",
    prizes: "",
    tagline: "",
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const field = (k: keyof typeof form, label: string, type = "text", required = true) => (
    <div className="space-y-1.5">
      <Label htmlFor={`plan-${k}`}>{label}</Label>
      <Input id={`plan-${k}`} type={type} value={form[k]} onChange={set(k)} required={required} />
    </div>
  );
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const body: EventIn = { ...form, tracks: form.tracks.split(",").map((t) => t.trim()).filter(Boolean) };
    create.mutate(body, {
      onSuccess: (r) => {
        toast.success(`${plural(r.posts.length, "post")} planned. Each waits in Approvals.`);
        onClose();
      },
      onError: (err) => toast.error(err.message),
    });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Plan promotion</DialogTitle>
          <DialogDescription>Builds a dated timeline of posts per channel. Nothing is posted until you approve each one.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid max-h-[65vh] gap-4 overflow-y-auto px-0.5 sm:grid-cols-2">
          <div className="sm:col-span-2">{field("name", "Event name")}</div>
          {field("start_date", "First day", "date")}
          {field("end_date", "Last day", "date")}
          {field("venue", "Venue")}
          {field("city", "City")}
          {field("registration_deadline", "Sign-ups close", "date")}
          {field("audience", "Who it is for")}
          {field("tracks", "Tracks (comma-separated)", "text", false)}
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="plan-prizes">Prizes (optional)</Label>
            <Textarea id="plan-prizes" value={form.prizes} onChange={set("prizes")} rows={2} />
          </div>
          <DialogFooter className="sm:col-span-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={create.isPending}>
              <CalendarPlus /> {create.isPending ? "Planning…" : "Plan posts"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function PromotionPage() {
  const posts = usePosts();
  const performance = usePerformance();
  const overTime = useSignupsOverTime();
  const review = useStrategyReview();
  const [channel, setChannel] = useState("");
  const [preview, setPreview] = useState<Post | null>(null);
  const [planning, setPlanning] = useState(false);

  const phases = useMemo(() => {
    const list = (posts.data ?? []).filter((p) => !channel || p.channel === channel).sort((a, b) => a.publish_at.localeCompare(b.publish_at));
    const by = new Map<string, Post[]>();
    for (const p of list) by.set(p.phase, [...(by.get(p.phase) ?? []), p]);
    return [...by.entries()];
  }, [posts.data, channel]);
  const channels = [...new Set((posts.data ?? []).map((p) => p.channel))].sort();
  const counts = (posts.data ?? []).reduce<Record<string, number>>((c, p) => ({ ...c, [p.status]: (c[p.status] ?? 0) + 1 }), {});

  return (
    <>
      <PageHeader
        title="Promotion"
        description="The post timeline, what each post looks like, and which channels bring sign-ups."
        actions={
          <>
            <Button
              variant="outline"
              disabled={review.isPending}
              onClick={() =>
                review.mutate(undefined, {
                  onSuccess: (r) =>
                    toast.success(r.adjustments.length ? `${plural(r.adjustments.length, "change")} suggested; each waits in Approvals.` : "No changes suggested: every channel is pulling its weight."),
                  onError: (e) => toast.error(e.message),
                })
              }
            >
              <Megaphone /> Review strategy
            </Button>
            <Button onClick={() => setPlanning(true)}>
              <CalendarPlus /> Plan posts
            </Button>
          </>
        }
      />

      <div className="mb-8 grid gap-6 lg:grid-cols-2">
        {performance.error ? <ErrorState error={performance.error} onRetry={() => void performance.refetch()} /> : !performance.data ? <Loading rows={5} /> : <SourcesChart rows={performance.data} />}
        {overTime.error ? (
          <ErrorState error={overTime.error} onRetry={() => void overTime.refetch()} />
        ) : !overTime.data ? (
          <Loading rows={5} />
        ) : overTime.data.length === 0 ? (
          <EmptyState title="No sign-ups yet">The running total appears once registrations come in.</EmptyState>
        ) : (
          <OverTimeChart days={overTime.data} />
        )}
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2>Timeline</h2>
        <p className="text-sm text-muted-foreground">
          {Object.entries(counts)
            .map(([s, n]) => `${n} ${s.toLowerCase().replace("proposed", "waiting")}`)
            .join(", ")}
        </p>
        {channels.length > 1 && (
          <NativeSelect aria-label="Channel" value={channel} onChange={(e) => setChannel(e.target.value)} className="ml-auto w-auto">
            <option value="">All channels</option>
            {channels.map((c) => (
              <option key={c} value={c}>
                {channelName(c)}
              </option>
            ))}
          </NativeSelect>
        )}
      </div>
      {posts.error ? (
        <ErrorState error={posts.error} onRetry={() => void posts.refetch()} />
      ) : !posts.data ? (
        <Loading rows={6} />
      ) : posts.data.length === 0 ? (
        <EmptyState title="No posts planned" action={<Button onClick={() => setPlanning(true)}>Plan posts</Button>}>
          Enter the event details to get a dated timeline of posts for each channel.
        </EmptyState>
      ) : (
        <ol className="space-y-8">
          {phases.map(([phase, list]) => (
            <li key={phase}>
              <h3 className="mb-3 font-semibold">
                {PHASE[phase] ?? phase} <span className="font-normal text-muted-foreground">({list.length})</span>
              </h3>
              <ol className="space-y-3">
                {list.map((p) => (
                  <PostCard key={p.post_id} post={p} onPreview={() => setPreview(p)} />
                ))}
              </ol>
            </li>
          ))}
        </ol>
      )}
      {preview && <PreviewDialog post={preview} onClose={() => setPreview(null)} />}
      {planning && <PlanDialog onClose={() => setPlanning(false)} />}
    </>
  );
}
