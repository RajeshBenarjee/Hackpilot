import {
  BedDouble,
  Bus,
  ClipboardList,
  Gavel,
  type LucideIcon,
  Megaphone,
  MessageSquareText,
  PhoneCall,
} from "lucide-react";
import {
  type Proposal,
  useJudgingProgress,
  useLeaders,
  usePickups,
  usePosts,
  useProposals,
  useRooms,
  useSettings,
  useSyncStatus,
} from "@/api/queries";
import { plural } from "@/lib/utils";

export type AgentStatus = "Running" | "Waiting for approval" | "Needs attention" | "Idle" | "Not started";

export interface Agent {
  id: string;
  name: string;
  purpose: string;
  icon: LucideIcon;
  status: AgentStatus;
  /** What it is doing or last did, in words, from live data. */
  task: string;
  /** ISO time of its last proposal or run; "" when the API has none. */
  lastRun: string;
  /** Proposals it has made (each one is a run that reached the approval queue). */
  runs: number;
  executed: number;
  failed: number;
  /** Where its work is shown. */
  to: string;
  /** Proposal kinds it produces, newest first in `history`. */
  history: Proposal[];
  /** How its text is written, when that applies. */
  engine?: string;
}

const KINDS: Record<string, string[]> = {
  promotion: ["promotion.publish_post", "promotion.strategy_adjustment"],
  registration: ["registration.purge_raw"],
  accommodation: ["logistics.room_plan"],
  transportation: ["logistics.pickup_plan", "logistics.pickup_replan"],
  voice: ["arrival.bot_invite"],
  judging: ["judging.panels", "judging.publish_results"],
  feedback: ["postevent.feedback_reminders", "postevent.certificates"],
};

function from(all: Proposal[], id: string) {
  const kinds = KINDS[id] ?? [];
  const history = all.filter((p) => kinds.includes(p.kind)).sort((a, b) => b.created_at.localeCompare(a.created_at));
  const latest = history[0];
  return {
    history,
    runs: history.length,
    executed: history.filter((p) => p.status === "EXECUTED").length,
    failed: history.filter((p) => p.status === "FAILED").length,
    pending: history.filter((p) => p.status === "PENDING").length,
    lastRun: latest ? (latest.decided_at ?? latest.created_at) : "",
    latestFailed: latest?.status === "FAILED",
  };
}

function base(h: ReturnType<typeof from>, active: boolean): AgentStatus {
  if (h.latestFailed) return "Needs attention";
  if (h.pending) return "Waiting for approval";
  if (active) return "Running";
  return h.runs ? "Idle" : "Not started";
}

/** Success share of finished runs, or null when nothing has finished. */
export function successRate(a: Pick<Agent, "executed" | "failed">): number | null {
  const done = a.executed + a.failed;
  return done ? a.executed / done : null;
}

/**
 * The seven HackPilot agents and their state, derived only from existing endpoints
 * (proposals, sync status, rooms, pickups, call status, judging progress, posts).
 * Nothing here is simulated: an agent with no data says "Not started".
 */
export function useAgents(): { agents: Agent[]; isPending: boolean; error: Error | null } {
  const proposals = useProposals();
  const settings = useSettings();
  const sync = useSyncStatus();
  const posts = usePosts();
  const rooms = useRooms();
  const pickups = usePickups();
  const leaders = useLeaders();
  const judging = useJudgingProgress();
  const all = proposals.data ?? [];
  const engine = settings.data ? (settings.data.llm ? "LLM-written, rules as fallback" : "Rule-based (no LLM key set)") : undefined;

  const promo = from(all, "promotion");
  const now = new Date().toISOString();
  const upcoming = (posts.data ?? []).filter((p) => p.status === "SCHEDULED" && p.publish_at > now).sort((a, b) => a.publish_at.localeCompare(b.publish_at));
  const published = (posts.data ?? []).filter((p) => p.status === "PUBLISHED").length;

  const reg = from(all, "registration");
  const s = sync.data;

  const acc = from(all, "accommodation");
  const housed = rooms.data?.rooms.reduce((n, r) => n + r.occupants.length, 0) ?? 0;

  const tr = from(all, "transportation");
  const voice = from(all, "voice");
  const ls = leaders.data ?? [];
  const calling = ls.filter((l) => l.status === "CALLING").length;
  const confirmed = ls.filter((l) => l.status === "CONFIRMED").length;
  const escalated = ls.filter((l) => l.status === "ESCALATED").length;

  const jd = from(all, "judging");
  const jp = judging.data;
  const fb = from(all, "feedback");

  const agents: Agent[] = [
    {
      id: "promotion",
      name: "Promotion Agent",
      purpose: "Plans the social post timeline, publishes approved posts and suggests channel changes from sign-up data.",
      icon: Megaphone,
      ...promo,
      status: base(promo, upcoming.length > 0),
      task: upcoming[0]
        ? `Next post "${upcoming[0].title}" is scheduled`
        : posts.data?.length
          ? `${published} of ${plural(posts.data.length, "post")} published`
          : "No campaign planned yet",
      to: "/promotion",
      engine,
    },
    {
      id: "registration",
      name: "Registration Intelligence Agent",
      purpose: "Reads the sign-up form, merges duplicates, standardizes colleges, cities and phones, and flags incomplete teams.",
      icon: ClipboardList,
      ...reg,
      lastRun: s?.at || reg.lastRun,
      status: s && !s.ok ? "Needs attention" : reg.pending ? "Waiting for approval" : s && s.interval_seconds > 0 ? "Running" : s?.at ? "Idle" : "Not started",
      task: !s
        ? "Checking the form status"
        : !s.ok
          ? `Form could not be read: ${s.error}`
          : s.interval_seconds > 0
            ? `Reads the form every ${Math.round(s.interval_seconds / 60)} min; last pull added ${plural(s.new, "answer")}`
            : s.at
              ? `Last pull added ${plural(s.new, "answer")}; runs when you pull`
              : "Runs when you pull new sign-ups",
      to: "/registrations",
    },
    {
      id: "accommodation",
      name: "Accommodation Agent",
      purpose: "Proposes room allocations by gender, capacity and team, then emails each guest once approved.",
      icon: BedDouble,
      ...acc,
      status: base(acc, false),
      task: rooms.data?.approved
        ? `${housed} of ${plural(rooms.data.guests, "guest")} housed${rooms.data.unassigned.length ? `, ${rooms.data.unassigned.length} without a bed` : ""}`
        : "No room plan approved yet",
      to: "/accommodation",
    },
    {
      id: "transportation",
      name: "Transportation Agent",
      purpose: "Groups arrivals into station pickups by time and vehicle, and re-plans when a call reports a delay.",
      icon: Bus,
      ...tr,
      status: base(tr, false),
      task: pickups.data?.approved
        ? `${plural(pickups.data.trips.length, "trip")} planned${pickups.data.unserved.length ? `, ${pickups.data.unserved.length} teams not covered` : ""}`
        : "No pickup plan approved yet",
      to: "/transportation",
    },
    {
      id: "voice",
      name: "Voice Confirmation Agent",
      purpose: "Calls each team leader to confirm their train or bus, retries unanswered calls and escalates problems.",
      icon: PhoneCall,
      ...voice,
      status: escalated ? "Needs attention" : calling ? "Running" : voice.pending ? "Waiting for approval" : ls.some((l) => l.attempts > 0) ? "Idle" : "Not started",
      task: ls.length
        ? `${confirmed} of ${plural(ls.length, "leader")} confirmed${calling ? `, ${calling} on a call` : ""}${escalated ? `, ${escalated} escalated` : ""}`
        : "No team leaders on the board yet",
      runs: voice.runs + ls.reduce((n, l) => n + l.attempts, 0),
      to: "/arrivals",
      engine: settings.data ? `Calls via ${settings.data.call_channel}` : undefined,
    },
    {
      id: "judging",
      name: "Judging Allocation Agent",
      purpose: "Builds judging panels by track expertise, avoids same-college conflicts and balances each judge's load.",
      icon: Gavel,
      ...jd,
      status: base(jd, !!jp && jp.expected > 0 && jp.submitted < jp.expected),
      task: jp?.expected ? `${jp.submitted} of ${plural(jp.expected, "score")} submitted` : "Panels not planned yet",
      to: "/judging",
    },
    {
      id: "feedback",
      name: "Feedback Analysis Agent",
      purpose: "Analyzes post-event feedback (NPS, tone, themes), sends reminders and certificates after approval.",
      icon: MessageSquareText,
      ...fb,
      status: base(fb, false),
      task: fb.runs ? `${plural(fb.executed, "action")} sent` : "Starts after the event",
      to: "/feedback",
      engine,
    },
  ];
  return {
    agents,
    isPending: proposals.isPending,
    error: proposals.error,
  };
}
