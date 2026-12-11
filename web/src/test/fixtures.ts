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

const quality: Schemas["DataQualityOut"] = {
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
export const progress: Schemas["ProgressOut"] = { expected: 0, submitted: 0, judges: [] };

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
  };
}
