import type { Schemas } from "@/api/client";

export const admin: Schemas["MeOut"] = { email: "admin@example.org", name: "Event Admin", role: "admin", station: "", judge_id: "" };
export const coordinator: Schemas["MeOut"] = { email: "coord1@example.org", name: "Coordinator One", role: "coordinator", station: "Secunderabad", judge_id: "" };

export const settings: Schemas["SettingsOut"] = {
  mode: "fake",
  auto_approve: false,
  call_channel: "phone",
  event_name: "HackPilot Test 2026",
  event_dates: "20-21 December 2026",
  judging_rooms: ["Hall A"],
  judges_per_room: 4,
  judging_main_criterion: "innovation",
  email: "outbox",
  google_sheet: false,
  telegram: false,
  llm: false,
  sign_in: true,
  web_base_url: "",
};

export function proposal(over: Partial<Schemas["ProposalOut"]> = {}): Schemas["ProposalOut"] {
  return {
    id: "PR-1",
    kind: "logistics.room_plan",
    title: "Room allocation",
    summary: "70 of 73 guests housed in 28 rooms.",
    payload: { rooms: 28, guests: 73 },
    status: "PENDING",
    created_at: "2026-12-11T10:00:00+00:00",
    decided_at: null,
    decided_by: "",
    result: "",
    error: "",
    ...over,
  };
}

export const quality: Schemas["DataQualityOut"] = {
  raw_rows: 111,
  participants: 100,
  teams: 25,
  duplicates_merged: 4,
  participants_with_issues: 9,
  clean_share: 0.91,
  issue_counts: {},
  team_issue_counts: {},
  rejected_by_reason: {},
  standardized: {},
  rejected: [],
  merges: [],
  action_items: [],
};

export const summary: Schemas["SummaryOut"] = {
  participants: 100,
  teams: 25,
  registrations_over_time: [],
  colleges: [],
  cities: [],
  states: [],
  tracks: [],
  skills: [],
  gender: [],
  accommodation: [],
  arrivals: [],
  sources: [],
  data_quality: quality,
  action_items: [
    { id: "A1", kind: "team_size", title: "Team too small", reason: "2 members" },
    { id: "A2", kind: "consent", title: "Missing consent", reason: "No consent" },
  ],
};

export const rooms: Schemas["RoomsOut"] = { approved: false, rooms: [], unassigned: [], guests: 0, beds: 0 };
export const progress: Schemas["ProgressOut"] = { expected: 0, submitted: 0, judges: [], missing: [] };

export function leader(over: Partial<Schemas["LeaderOut"]> = {}): Schemas["LeaderOut"] {
  return {
    row_id: "L1",
    name: "Asha Rao",
    group_name: "Byte Ninjas",
    mode: "train",
    station: "Secunderabad",
    expected_arrival: "2026-12-19 18:00",
    coordinator: "Coordinator One",
    status: "CONFIRMED",
    reached: true,
    attempts: 1,
    eta: null,
    delay_minutes: null,
    notes: "",
    registered_with_bot: true,
    ...over,
  };
}

export const audit: Schemas["AuditOut"][] = [
  { at: "2026-12-11T09:00:00+00:00", actor: "admin@example.org", kind: "promotion.post", title: "Launch post", outcome: "EXECUTED", detail: "", proposal_id: "PR-0" },
];

/** Everything the signed-in admin shell and Overview ask for. */
export function adminApi(): Record<string, unknown> {
  return {
    "GET /auth/me": admin,
    "GET /settings": settings,
    "GET /analytics/summary": summary,
    "GET /logistics/rooms": rooms,
    "GET /judging/progress": progress,
    "GET /status": [leader(), leader({ row_id: "L2", name: "Ravi K", status: "DELAYED", reached: true })],
    "GET /proposals": [proposal()],
    "GET /audit-log": audit,
    "GET /registration/teams": teams,
    "GET /registration/sync-status": { at: "", ok: true, new: 0, participants: 100, interval_seconds: 0, error: "" },
    "GET /promotion/posts": [],
    "GET /judging/panels": { approved: false, panels: [], conflicts_avoided: 0 },
    "GET /logistics/pickups": { approved: false, trips: [], unserved: [] },
  };
}

export function participant(over: Partial<Schemas["ParticipantOut"]> = {}): Schemas["ParticipantOut"] {
  return {
    id: "P1",
    name: "Asha Rao",
    email: "a***@example.com",
    phone: "+91******1028",
    college: "IIT Hyderabad",
    city: "Hyderabad",
    state: "Telangana",
    gender: "female",
    team_id: "T1",
    role: "leader",
    skills: ["python"],
    track: "AI/ML",
    needs_accommodation: true,
    arrival_station: "Secunderabad Junction",
    arrival_time: "2026-12-20T09:00:00+05:30",
    source: "instagram",
    created_at: "2026-12-01T10:00:00+05:30",
    issues: [],
    ...over,
  };
}

export const teams: Schemas["TeamOut"][] = [
  { team_id: "T1", name: "Byte Ninjas", leader_participant_id: "P1", track: "AI/ML", college: "IIT Hyderabad", size: 4, issues: [] },
  { team_id: "T2", name: "Null Crew", leader_participant_id: "", track: "Web3", college: "PES University", size: 2, issues: ["TEAM_TOO_SMALL"] },
];

export function registrationApi(): Record<string, unknown> {
  return {
    ...adminApi(),
    "GET /registration/participants": [
      participant(),
      participant({ id: "P2", name: "Ravi Kumar", team_id: "T2", role: "member", track: "Web3", needs_accommodation: false, issues: ["INVALID_PHONE"] }),
    ],
    "GET /registration/teams": teams,
    "GET /analytics/data-quality": quality,
    "GET /registration/sync-status": syncStatus,
  };
}

export const syncStatus: Schemas["SyncStatusOut"] = { interval_seconds: 300, at: "2026-12-01T09:00:00+05:30", ok: true, new: 2, participants: 2, error: "" };

export const roomsPlan: Schemas["RoomsOut"] = {
  approved: true,
  guests: 3,
  beds: 4,
  rooms: [
    { room_id: "A101", building: "Block A", floor: "1", gender: "male", capacity: 2, occupants: [{ participant_id: "P2", name: "Ravi Kumar", team_id: "T2" }] },
    { room_id: "B101", building: "Block B", floor: "1", gender: "female", capacity: 2, occupants: [{ participant_id: "P1", name: "Asha Rao", team_id: "T1" }] },
  ],
  unassigned: [{ participant_id: "P3", name: "Meera N", reason: "no female bed left" }],
};

export const pickupsPlan: Schemas["PickupsOut"] = {
  approved: true,
  trips: [
    { trip_id: "K1", vehicle_id: "V2", station: "Kacheguda", coordinator: "Rohan", pickup_at: "2026-12-20T06:30:00+05:30", teams: [{ team_id: "T1", name: "Byte Ninjas" }], seats_used: 4, capacity: 12 },
    { trip_id: "S1", vehicle_id: "V1", station: "Secunderabad Junction", coordinator: "Isha", pickup_at: "2026-12-20T10:00:00+05:30", teams: [{ team_id: "T2", name: "Null Crew" }], seats_used: 4, capacity: 4 },
  ],
  unserved: [],
};

export const teamArrivals: Schemas["TeamArrivalOut"][] = [
  { team_id: "T1", team_name: "Byte Ninjas", station: "Kacheguda", expected: "2026-12-20T06:25:00+05:30", delay_minutes: 20, effective: "2026-12-20T06:45:00+05:30", people: 4, status: "DELAYED" },
  { team_id: "T2", team_name: "Null Crew", station: "Secunderabad Junction", expected: "2026-12-20T09:50:00+05:30", delay_minutes: 0, effective: "2026-12-20T09:50:00+05:30", people: 4, status: "CONFIRMED" },
];

export function logisticsApi(): Record<string, unknown> {
  return {
    ...adminApi(),
    "GET /logistics/rooms": roomsPlan,
    "GET /logistics/pickups": pickupsPlan,
    "GET /logistics/arrivals": teamArrivals,
    "GET /logistics/replans": [
      {
        proposal_id: "PR-7",
        title: "Re-plan pickups (Byte Ninjas delayed 20 min)",
        status: "PENDING",
        created_at: "2026-12-20T06:00:00+05:30",
        decided_at: null,
        decided_by: "",
        result: "",
        changes: [{ team_id: "T1", team_name: "Byte Ninjas", before: "V2 at 06:30, Kacheguda", after: "V5 at 07:00, Kacheguda" }],
      },
    ],
  };
}

export const judge: Schemas["MeOut"] = { email: "judge01@example.org", name: "Dr. Lakshmi Bose", role: "judge", station: "", judge_id: "J01" };

const CRITERIA = ["innovation", "technical", "impact", "presentation"];

export function assignment(over: Partial<Schemas["Assignment"]> = {}): Schemas["Assignment"] {
  return {
    team_id: "T1",
    team_name: "Byte Ninjas",
    track: "AI/ML",
    room: "Hall A",
    start: "2026-12-20T10:00:00+05:30",
    end: "2026-12-20T10:15:00+05:30",
    submitted: false,
    total: null,
    criteria: CRITERIA,
    ...over,
  };
}

export const panelsPlan: Schemas["PanelsOut"] = {
  approved: true,
  conflicts_avoided: [["J02", "T1"]],
  panels: [
    {
      room: "Hall A",
      judges: ["J01", "J02"],
      judge_names: [
        { judge_id: "J01", name: "Dr. Lakshmi Bose" },
        { judge_id: "J02", name: "Dr. Arjun Kulkarni" },
      ],
      slots: [{ team_id: "T1", team_name: "Byte Ninjas", start: "2026-12-20T10:00:00+05:30", end: "2026-12-20T10:15:00+05:30" }],
    },
  ],
};

export function judgingApi(): Record<string, unknown> {
  return {
    ...adminApi(),
    "GET /judging/panels": panelsPlan,
    "GET /judging/progress": {
      expected: 2,
      submitted: 1,
      judges: [
        { judge_id: "J01", submitted: 1, expected: 1 },
        { judge_id: "J02", submitted: 0, expected: 1 },
      ],
      missing: [{ judge_id: "J02", judge_name: "Dr. Arjun Kulkarni", team_id: "T1", team_name: "Byte Ninjas", room: "Hall A", end: "2026-12-20T10:15:00+05:30", overdue: true }],
    },
    "GET /judging/leaderboard": {
      released: false,
      overall: [
        { rank: 1, team_id: "T1", team_name: "Byte Ninjas", track: "AI/ML", score: 0.812, raw: 8.25, judges: 2, tied: false, tie_break: "" },
        { rank: 2, team_id: "T2", team_name: "Null Crew", track: "Web3", score: -0.812, raw: 6.5, judges: 2, tied: false, tie_break: "" },
      ],
      action_items: [],
      tracks: ["AI/ML", "Web3"],
      judges: [{ judge_id: "J01", scored: 2, mean: 7.4, std: 0.9 }],
    },
  };
}

export function post(over: Partial<Schemas["PostOut"]> = {}): Schemas["PostOut"] {
  return {
    post_id: "PO-1",
    plan_id: "PL-1",
    phase: "launch",
    channel: "instagram",
    publish_at: "2026-12-12T18:00:00+05:30",
    status: "SCHEDULED",
    proposal_id: "PR-1",
    title: "HackPilot Hyderabad 2026: Launch (instagram)",
    subject: "",
    text: "Registrations are OPEN for HackPilot Hyderabad 2026!",
    link: "https://forms.example/register?utm_source=instagram",
    receipt: "",
    error: "",
    poster: "/promotion/posts/PO-1/poster.png",
    ...over,
  };
}

export const posts: Schemas["PostOut"][] = [
  post(),
  post({ post_id: "PO-2", channel: "telegram", status: "PROPOSED", title: "HackPilot Hyderabad 2026: Launch (telegram)", poster: "" }),
  post({ post_id: "PO-3", phase: "last_call", publish_at: "2026-12-14T18:00:00+05:30", channel: "email", status: "PROPOSED", subject: "Last call: registrations close 15 Dec!", title: "Last call (email)" }),
];

export function promotionApi(): Record<string, unknown> {
  return {
    ...adminApi(),
    "GET /promotion/posts": posts,
    "GET /promotion/performance": [
      { channel: "instagram", posts: 2, signups: 20, signups_per_post: 10 },
      { channel: "referral", posts: 0, signups: 13, signups_per_post: null },
    ],
    "GET /analytics/registrations-over-time": [
      { date: "2026-10-20", count: 3, cumulative: 3 },
      { date: "2026-10-21", count: 2, cumulative: 5 },
    ],
  };
}
