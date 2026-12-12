import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Schemas, unwrap } from "./client";
import { POLL_MS, useLive } from "./live";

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

/** Scores arrive without a live event, so judging always polls. */
export function useJudgingProgress() {
  return useQuery({
    queryKey: ["judging", "progress"],
    queryFn: () => unwrap(api.GET("/judging/progress")),
    refetchInterval: POLL_MS,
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

export function useParticipants(enabled = true) {
  return useQuery({
    queryKey: ["registration", "participants"],
    enabled,
    queryFn: () => unwrap(api.GET("/registration/participants")),
  });
}

export function useTeams(enabled = true) {
  return useQuery({
    queryKey: ["registration", "teams"],
    enabled,
    queryFn: () => unwrap(api.GET("/registration/teams")),
  });
}

export function useDataQuality() {
  return useQuery({
    queryKey: ["registration", "quality"],
    queryFn: () => unwrap(api.GET("/analytics/data-quality")),
  });
}

/** How the last Google Form pull went (the server's timer or the button). */
export function useSyncStatus() {
  return useQuery({
    queryKey: ["registration", "sync-status"],
    queryFn: () => unwrap(api.GET("/registration/sync-status")),
    refetchInterval: POLL_MS,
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

// --- Judging --------------------------------------------------------------------

export type Panels = Schemas["PanelsOut"];
export type Progress = Schemas["ProgressOut"];
export type Leaderboard = Schemas["LeaderboardOut"];
export type MyJudging = Schemas["MyJudgingOut"];
export type Assignment = Schemas["Assignment"];
export type ScoreIn = Schemas["ScoreIn"];

export function usePanels() {
  return useQuery({ queryKey: ["judging", "panels"], queryFn: () => unwrap(api.GET("/judging/panels")) });
}

export function useLeaderboard(track: string) {
  return useQuery({
    queryKey: ["judging", "leaderboard", track],
    queryFn: () => unwrap(api.GET("/judging/leaderboard", { params: { query: track ? { track } : {} } })),
    refetchInterval: POLL_MS,
  });
}

export function usePlanPanels() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/judging/panels/plan")),
    onSettled: () => qc.invalidateQueries(),
  });
}

export function usePublishResults() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/judging/results/publish")),
    onSettled: () => qc.invalidateQueries(),
  });
}

export function useSimulateJudges() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/judging/simulate")),
    onSettled: () => qc.invalidateQueries({ queryKey: ["judging"] }),
  });
}

/** The signed-in judge's teams. */
export function useMyJudging() {
  return useQuery({ queryKey: ["judging", "me"], queryFn: () => unwrap(api.GET("/judging/me")) });
}

export function useScoreMyTeam() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ teamId, body }: { teamId: string; body: ScoreIn }) =>
      unwrap(api.POST("/judging/me/scores/{team_id}", { params: { path: { team_id: teamId } }, body })),
    onSettled: () => qc.invalidateQueries({ queryKey: ["judging", "me"] }),
  });
}

/** A one-time scoring link (no sign-in): reading it does not use it up. */
export function useScoreLink(token: string) {
  return useQuery({
    queryKey: ["score-link", token],
    queryFn: () => unwrap(api.GET("/judging/score/{token}/form", { params: { path: { token } } })),
    retry: false,
  });
}

export function useSubmitScoreLink(token: string) {
  return useMutation({
    mutationFn: (body: ScoreIn) =>
      unwrap(api.POST("/judging/score/{token}/submit", { params: { path: { token } }, body })),
  });
}

// --- Promotion ------------------------------------------------------------------

export type Post = Schemas["PostOut"];
export type EventIn = Schemas["EventIn"];

export function usePosts() {
  const { refetchInterval } = useLive();
  return useQuery({ queryKey: ["promotion", "posts"], queryFn: () => unwrap(api.GET("/promotion/posts")), refetchInterval });
}

export function usePerformance() {
  return useQuery({ queryKey: ["promotion", "performance"], queryFn: () => unwrap(api.GET("/promotion/performance")) });
}

export function useSignupsOverTime() {
  return useQuery({
    queryKey: ["promotion", "over-time"],
    queryFn: () => unwrap(api.GET("/analytics/registrations-over-time")),
  });
}

export function useCreatePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: EventIn) => unwrap(api.POST("/promotion/plan", { body })),
    onSettled: () => qc.invalidateQueries(),
  });
}

export function usePublishNow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (postId: string) =>
      unwrap(api.POST("/promotion/posts/{post_id}/publish-now", { params: { path: { post_id: postId } } })),
    onSettled: () => qc.invalidateQueries({ queryKey: ["promotion"] }),
  });
}

export function useStrategyReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/promotion/strategy-review")),
    onSettled: () => qc.invalidateQueries(),
  });
}

// --- Post-event -----------------------------------------------------------------

/** GET /postevent/feedback (the API leaves it untyped; this is its shape). */
export interface FeedbackAnalysis {
  invited: number;
  responses: number;
  response_rate: number;
  average_rating: number | null;
  nps: number | null;
  promoters: number;
  passives: number;
  detractors: number;
  tones: Record<string, number>;
  themes: { name: string; praised: number; criticised: number }[];
  praise: string[];
  complaints: string[];
  summary: string;
  summary_source: string;
}


export function useFeedback(enabled = true) {
  return useQuery({
    queryKey: ["postevent", "feedback"],
    enabled,
    queryFn: async () => (await unwrap(api.GET("/postevent/feedback"))) as unknown as FeedbackAnalysis,
  });
}

/** The final report as Markdown (plain text). */
export function useReport() {
  return useQuery({
    queryKey: ["postevent", "report"],
    queryFn: async () => {
      const result = await api.GET("/postevent/report", { parseAs: "text" });
      return unwrap(Promise.resolve(result)) as unknown as Promise<string>;
    },
  });
}

/** POSTs that answer with a proposal (or null when there is nothing to propose). */
type ProposingPath = "/postevent/certificates/send" | "/postevent/feedback/reminders" | "/postevent/purge";

export function usePropose(path: ProposingPath) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (await unwrap(api.POST(path))) as unknown as ProposalRef | null,
    onSettled: () => qc.invalidateQueries(),
  });
}

export function useRenderCertificates() {
  return useMutation({
    mutationFn: async () =>
      (await unwrap(api.POST("/postevent/certificates/render"))) as unknown as {
        rendered: number;
        achievement: number;
        files: string[];
      },
  });
}

export function useBuildReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (await unwrap(api.POST("/postevent/report"))) as unknown as { markdown: string; pdf: string },
    onSettled: () => qc.invalidateQueries({ queryKey: ["postevent", "report"] }),
  });
}
