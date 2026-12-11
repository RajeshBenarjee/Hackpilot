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

export function useRooms() {
  return useQuery({
    queryKey: ["logistics", "rooms"],
    queryFn: () => unwrap(api.GET("/logistics/rooms")),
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
