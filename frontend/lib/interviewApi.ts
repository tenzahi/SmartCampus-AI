import { apiFetch } from "@/lib/api";

export type InterviewQuestionType =
  | "single_choice"
  | "multiple_choice"
  | "short_text"
  | "free_text";

export type InterviewOption = {
  id: string;
  label: string;
};

export type InterviewQuestion = {
  id: number;
  question_type: InterviewQuestionType;
  prompt: string;
  difficulty?: string | null;
  options?: InterviewOption[];
};

export type InterviewSessionStatus = "in_progress" | "completed";

export type InterviewSession = {
  id: number;
  programme_id?: number | null;
  programme_name?: string | null;
  status: InterviewSessionStatus;
  total_questions?: number | null;
  estimated_duration_minutes?: number | null;
  difficulty?: string | null;
  current_index: number;
  started_at: string;
  completed_at?: string | null;
};

export type InterviewAnswerValue = {
  selected_option_ids?: string[];
  text?: string;
};

export type InterviewSessionDetail = InterviewSession & {
  questions: InterviewQuestion[];
  answers: Record<number, InterviewAnswerValue>;
};

export type InterviewReport = {
  session_id: number;
  estimated_level: string;
  score?: number | null;
  max_score?: number | null;
  mastered_skills: string[];
  strengths: string[];
  improvements: string[];
  summary: string;
  unreliable_questions?: Array<{
    question_id: number;
    prompt?: string;
    reason: string;
  }>;
};

export async function listInterviewSessions(
  jwtToken: string | null | undefined,
): Promise<InterviewSession[]> {
  return apiFetch<InterviewSession[]>(
    "/api/interviews/sessions",
    { method: "GET" },
    jwtToken,
  );
}

export async function startInterviewSession(
  programmeId: number | null | undefined,
  jwtToken: string | null | undefined,
): Promise<InterviewSessionDetail> {
  return apiFetch<InterviewSessionDetail>(
    "/api/interviews/sessions",
    {
      method: "POST",
      body: JSON.stringify({ programme_id: programmeId ?? null }),
    },
    jwtToken,
  );
}

export async function getInterviewSession(
  sessionId: number,
  jwtToken: string | null | undefined,
): Promise<InterviewSessionDetail> {
  return apiFetch<InterviewSessionDetail>(
    `/api/interviews/sessions/${sessionId}`,
    { method: "GET" },
    jwtToken,
  );
}

export async function saveInterviewAnswer(
  sessionId: number,
  payload: {
    question_id: number;
    answer: InterviewAnswerValue;
    current_index?: number;
  },
  jwtToken: string | null | undefined,
): Promise<{ saved: boolean }> {
  return apiFetch<{ saved: boolean }>(
    `/api/interviews/sessions/${sessionId}/answers`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    jwtToken,
  );
}

export async function submitInterviewSession(
  sessionId: number,
  jwtToken: string | null | undefined,
): Promise<InterviewReport> {
  return apiFetch<InterviewReport>(
    `/api/interviews/sessions/${sessionId}/submit`,
    { method: "POST" },
    jwtToken,
  );
}

export async function getInterviewReport(
  sessionId: number,
  jwtToken: string | null | undefined,
): Promise<InterviewReport> {
  return apiFetch<InterviewReport>(
    `/api/interviews/sessions/${sessionId}/report`,
    { method: "GET" },
    jwtToken,
  );
}
