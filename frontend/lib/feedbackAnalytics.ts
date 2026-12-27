import { useQuery } from "@tanstack/react-query";
import {
  getFeedbackAnalyticsReasons,
  getFeedbackAnalyticsSummary,
  getFeedbackAnalyticsTrend,
  getFeedbackAnalysisRun,
  listFeedbackAnalysisRuns,
  type FeedbackAnalyticsReasonsResponse,
  type FeedbackAnalyticsSummary,
  type FeedbackAnalyticsTrendResponse,
  type FeedbackAnalysisRunDetail,
  type FeedbackAnalysisRunListResponse,
} from "@/lib/api";

/* -------------------------------------------------------------------------
   Clés de requête React Query v5 — cohérentes avec le reste du projet.
   ------------------------------------------------------------------------ */

export type {
  FeedbackAnalyticsSummary,
  FeedbackAnalyticsTrendResponse,
  FeedbackAnalyticsTrendPoint,
  FeedbackAnalyticsReasonsResponse,
  FeedbackAnalysisRunRead,
  FeedbackAnalysisRunDetail,
  FeedbackAnalysisRunListResponse,
} from "@/lib/api";

export const feedbackAnalyticsKeys = {
  summary: ["feedback_analytics", "summary"],
  trend: ["feedback_analytics", "trend"],
  reasons: ["feedback_analytics", "reasons"],
  runs: ["feedback_analysis_runs"],
  run: (runId: number) => ["feedback_analysis_runs", runId],
};

/* -------------------------------------------------------------------------
   Hooks — Task 1 : statistiques globales des feedbacks.
   ------------------------------------------------------------------------ */

export function useFeedbackAnalyticsSummary(token: string | null) {
  return useQuery<FeedbackAnalyticsSummary>({
    queryKey: feedbackAnalyticsKeys.summary,
    queryFn: () => getFeedbackAnalyticsSummary(token!),
    enabled: !!token,
  });
}

export function useFeedbackAnalyticsTrend(token: string | null) {
  return useQuery<FeedbackAnalyticsTrendResponse>({
    queryKey: feedbackAnalyticsKeys.trend,
    queryFn: () => getFeedbackAnalyticsTrend(token!),
    enabled: !!token,
  });
}

export function useFeedbackAnalyticsReasons(token: string | null) {
  return useQuery<FeedbackAnalyticsReasonsResponse>({
    queryKey: feedbackAnalyticsKeys.reasons,
    queryFn: () => getFeedbackAnalyticsReasons(token!),
    enabled: !!token,
  });
}

/* -------------------------------------------------------------------------
   Hooks — Task 2 : historique et détail des runs d'analyse.
   ------------------------------------------------------------------------ */

export function useFeedbackAnalysisRuns(token: string | null) {
  return useQuery<FeedbackAnalysisRunListResponse>({
    queryKey: feedbackAnalyticsKeys.runs,
    queryFn: () => listFeedbackAnalysisRuns(token!),
    enabled: !!token,
  });
}

export function useFeedbackAnalysisRun(
  runId: number | null,
  token: string | null,
) {
  return useQuery<FeedbackAnalysisRunDetail>({
    queryKey: feedbackAnalyticsKeys.run(runId ?? 0),
    queryFn: () => getFeedbackAnalysisRun(runId!, token!),
    enabled: !!token && runId != null && runId > 0,
  });
}
