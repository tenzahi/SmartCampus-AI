import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetcher } from "./api";

export interface PendingEvaluation {
  session_id: number;
  candidate_id: number;
  candidate_email: string;
  candidate_name: string | null;
  status: string;
  total_questions: number;
  answer_count: number;
  created_at: string;
  completed_at: string | null;
}

export interface EvaluationSummary {
  id: number;
  session_id: number;
  candidate_id: number;
  candidate_email: string;
  candidate_name: string | null;
  evaluator_id: number;
  evaluator_email: string;
  evaluator_name: string | null;
  overall_score: number;
  created_at: string;
  updated_at: string;
  report_id: number | null;
}

export interface EvaluationWorkspace {
  session_id: number;
  candidate_id: number;
  candidate_email: string;
  candidate_name: string | null;
  status: string;
  current_question_index: number;
  total_questions: number;
  answer_count: number;
  answers: Array<{
    answer_id: number;
    question_id: number;
    question_text: string;
    question_category: string | null;
    question_type: string | null;
    question_score_weight: number;
    answer_text: string;
    submitted_at: string;
  }>;
  criteria: Array<{
    id: number;
    name: string;
    description: string | null;
    max_score: number;
    is_active: boolean;
    created_at: string;
    updated_at: string;
  }>;
  already_evaluated: boolean;
  evaluation_id: number | null;
  report_id: number | null;
}

export interface CompetencyReport {
  id: number;
  evaluation_id: number;
  session_id: number;
  candidate_id: number;
  candidate_email: string;
  candidate_name: string | null;
  evaluator_id: number;
  evaluator_email: string;
  evaluator_name: string | null;
  overall_score: number;
  strengths: string | null;
  areas_for_improvement: string | null;
  comments: string | null;
  generated_at: string;
  created_at: string;
  updated_at: string;
  interview_completed_at: string | null;
  criterion_scores: Array<{
    id: number;
    evaluation_id: number;
    criterion_id: number;
    criterion_name: string;
    max_score: number;
    score: number;
    comment: string | null;
    created_at: string;
    updated_at: string;
  }>;
  report_data: {
    candidate: {
      id: number;
      email: string;
      full_name: string | null;
    };
    interview: {
      session_id: number;
      status: string;
      total_questions: number;
      started_at: string;
      completed_at: string;
    };
    evaluator: {
      id: number;
      email: string | null;
      full_name: string | null;
    };
    evaluation: {
      overall_score: number;
      strengths: string | null;
      areas_for_improvement: string | null;
      comments: string | null;
    };
    criterion_scores: Array<{
      criterion_id: number;
      score: number;
      comment: string | null;
    }>;
    generated_at: string;
  };
}

export async function getPendingEvaluations(
  token?: string,
): Promise<PendingEvaluation[]> {
  return fetcher(
    `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations/pending`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    },
  );
}

export async function getEvaluations(
  token?: string,
): Promise<EvaluationSummary[]> {
  return fetcher(
    `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    },
  );
}

export function usePendingEvaluations(token?: string | null) {
  return useQuery<PendingEvaluation[]>(
    {
      queryKey: ["pending_evaluations"],
      queryFn: () =>
        fetcher(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations/pending`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          },
        ),
      enabled: !!token,
    }
  );
}

export function useEvaluations(token?: string | null, evaluatorId?: number) {
  const queryKey = evaluatorId ? ["evaluations", evaluatorId] : ["evaluations"];
  return useQuery<EvaluationSummary[]>({
    queryKey,
    queryFn: () =>
      fetcher(
        `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        },
      ),
    enabled: !!token,
  });
}

export function useEvaluationWorkspace(sessionId: number, token?: string | null) {
  return useQuery<EvaluationWorkspace>(
    {
      queryKey: ["evaluation_workspace", sessionId],
      queryFn: () =>
        fetcher(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations/session/${sessionId}`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          },
        ),
      enabled: !!token && sessionId > 0,
    }
  );
}

interface CreateEvaluationPayload {
  criterion_scores: Array<{ criterion_id: number; score: number; comment?: string }>;
  strengths?: string;
  areas_for_improvement?: string;
  comments?: string;
}

export function useCreateEvaluation() {
  const queryClient = useQueryClient();
  return useMutation<EvaluationSummary, Error, { sessionId: number; payload: CreateEvaluationPayload; token: string }>(
    {
      mutationFn: async ({ sessionId, payload, token }) => {
        const response = await fetcher(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/evaluations/session/${sessionId}`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify(payload),
          },
        );
        if (!response.ok) {
          const err = await response.json();
          throw new Error(err.error || err.detail || "Erreur lors de la création de l'évaluation");
        }
        return response.json();
      },
      onSuccess: (data) => {
        queryClient.invalidateQueries({ queryKey: ["pending_evaluations"] });
        queryClient.invalidateQueries({ queryKey: ["evaluations"] });
        queryClient.invalidateQueries({ queryKey: ["evaluation_workspace", data.session_id] });
      },
    }
  );
}

export function useReportBySession(sessionId: number, token?: string | null) {
  return useQuery<CompetencyReport>(
    {
      queryKey: ["report_by_session", sessionId],
      queryFn: () =>
        fetcher(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/reports/session/${sessionId}`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          },
        ),
      enabled: !!token && sessionId > 0,
    }
  );
}

export function useReport(reportId: number, token?: string | null) {
  return useQuery<CompetencyReport>(
    {
      queryKey: ["report", reportId],
      queryFn: () =>
        fetcher(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/interview/reports/${reportId}`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          },
        ),
      enabled: !!token && reportId > 0,
    }
  );
}