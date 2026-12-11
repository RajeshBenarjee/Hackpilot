import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Schemas, unwrap } from "./client";
import { useLive } from "./live";

export type Proposal = Schemas["ProposalOut"];
export type ProposalStatus = Proposal["status"];
export type AuditEntry = Schemas["AuditOut"];
export type Leader = Schemas["LeaderOut"];
export type Settings = Schemas["SettingsOut"];

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => unwrap(api.GET("/settings")),
    staleTime: 5 * 60_000,
  });
}

export function useSummary() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["overview", "summary"],
    queryFn: () => unwrap(api.GET("/analytics/summary")),
    refetchInterval,
  });
}

export function useLeaders() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["status"],
    queryFn: () => unwrap(api.GET("/status")),
    refetchInterval,
  });
}

export function useRooms(enabled = true) {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["logistics", "rooms"],
    enabled,
    queryFn: () => unwrap(api.GET("/logistics/rooms")),
    refetchInterval,
  });
}

export function useJudgingProgress() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["judging", "progress"],
    queryFn: () => unwrap(api.GET("/judging/progress")),
    refetchInterval,
  });
}

export function useProposals(status?: ProposalStatus, enabled = true) {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["proposals", status ?? "all"],
    enabled,
    queryFn: () =>
      unwrap(api.GET("/proposals", { params: { query: status ? { status } : {} } })),
    refetchInterval,
  });
}

export function useAuditLog() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["audit"],
    queryFn: () => unwrap(api.GET("/audit-log")),
    refetchInterval,
  });
}

export function useDecide() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      approve,
      by,
      reason = "",
    }: {
      id: string;
      approve: boolean;
      by: string;
      reason?: string;
    }) => {
      const params = { path: { proposal_id: id } };
      const body = { by, reason };
      return unwrap(
        approve
          ? api.POST("/proposals/{proposal_id}/approve", { params, body })
          : api.POST("/proposals/{proposal_id}/reject", { params, body }),
      );
    },
    onSettled: () => qc.invalidateQueries(),
  });
}

// --- Registrations --------------------------------------------------------------

export type Participant = Schemas["ParticipantOut"];
export type Team = Schemas["TeamOut"];
export type Quality = Schemas["DataQualityOut"];
export type IngestResult = Schemas["IngestOut"];

export function useParticipants() {
  return useQuery({
    queryKey: ["registration", "participants"],
    queryFn: () => unwrap(api.GET("/registration/participants")),
  });
}

export function useTeams() {
  return useQuery({
    queryKey: ["registration", "teams"],
    queryFn: () => unwrap(api.GET("/registration/teams")),
  });
}

export function useDataQuality() {
  return useQuery({
    queryKey: ["registration", "quality"],
    queryFn: () => unwrap(api.GET("/analytics/data-quality")),
  });
}

/** Pull new rows from the sign-up form, or clean an uploaded CSV. */
export function useIngest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (csv?: string) =>
      unwrap(
        csv === undefined
          ? api.POST("/registration/ingest-form")
          : api.POST("/registration/upload", {
              body: csv,
              headers: { "Content-Type": "text/csv" },
              bodySerializer: (b: string) => b,
            }),
      ),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export function useLeadersPreview(enabled: boolean) {
  return useQuery({
    queryKey: ["registration", "leaders-preview"],
    enabled,
    queryFn: () => unwrap(api.GET("/registration/leaders/preview")),
    staleTime: 0,
  });
}

export function useLeadersSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/registration/leaders/sync")),
    onSuccess: () => qc.invalidateQueries(),
  });
}

// --- Arrivals -------------------------------------------------------------------

export type Campaign = Schemas["CampaignOut"];
export type Unregistered = Schemas["UnregisteredOut"];

export function useStartCalls() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/start-calls")),
    onSettled: () => qc.invalidateQueries({ queryKey: ["status"] }),
  });
}

export function useCallOne() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rowId: string) => unwrap(api.POST("/calls/{row_id}", { params: { path: { row_id: rowId } } })),
    onSettled: () => qc.invalidateQueries({ queryKey: ["status"] }),
  });
}

export function useUnregistered(enabled: boolean) {
  return useQuery({
    queryKey: ["status", "unregistered"],
    enabled,
    queryFn: () => unwrap(api.GET("/bot-invites")),
  });
}

export function useProposeInvites() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/bot-invites")),
    onSettled: () => qc.invalidateQueries(),
  });
}

// --- Logistics ------------------------------------------------------------------

export type Rooms = Schemas["RoomsOut"];
export type Pickups = Schemas["PickupsOut"];
export type Trip = Schemas["TripOut"];
export type TeamArrival = Schemas["TeamArrivalOut"];
export type Replan = Schemas["ReplanOut"];
export type ProposalRef = Schemas["ProposalRefOut"];

export function usePickups() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["logistics", "pickups"],
    queryFn: () => unwrap(api.GET("/logistics/pickups")),
    refetchInterval,
  });
}

export function useTeamArrivals() {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["logistics", "arrivals"],
    queryFn: () => unwrap(api.GET("/logistics/arrivals")),
    refetchInterval,
  });
}

export function useReplans(enabled: boolean) {
  const { refetchInterval } = useLive();
  return useQuery({
    queryKey: ["logistics", "replans"],
    enabled,
    queryFn: () => unwrap(api.GET("/logistics/replans")),
    refetchInterval,
  });
}

/** Solve rooms or pickups; the plan waits in Approvals unless auto-approve is on. */
export function usePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (what: "rooms" | "pickups"): Promise<ProposalRef> =>
      unwrap(api.POST(what === "rooms" ? "/logistics/rooms/plan" : "/logistics/pickups/plan")),
    onSettled: () => qc.invalidateQueries(),
  });
}
