const API_URL = process.env.NEXT_PUBLIC_API_URL;
export const CHAT_MESSAGE_MAX_LENGTH = 4000;

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function getApiErrorMessage(data: unknown, fallback: string): string {
  if (typeof data !== "object" || data === null) return fallback;

  if ("error" in data && typeof data.error === "string") return data.error;

  if (!("detail" in data)) return fallback;
  const detail = data.detail;
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return fallback;

  const messages = detail.flatMap((issue) => {
    if (typeof issue !== "object" || issue === null || !("msg" in issue)) return [];
    return typeof issue.msg === "string" ? [issue.msg] : [];
  });
  return messages.length > 0 ? messages.join("; ") : fallback;
}

/**
 * Appel JSON sur une URL complete (utilise par les hooks React Query des
 * entretiens, SA-80). Leve une ApiError si la reponse n'est pas OK.
 */
export async function fetcher<T = unknown>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(getApiErrorMessage(data, `Erreur ${response.status}`), response.status);
  }
  return data as T;
}

export async function apiFetch<T = unknown>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  const isFormData =
    typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError("Impossible de contacter le serveur.", 0);
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new ApiError(getApiErrorMessage(data, "La requête a échoué."), response.status);
  }
  return data as T;
}

// --- SESSIONS VISITEURS ---
export async function createGuestSession() {
  return apiFetch<{ guest_session_id: string; guest_token: string }>("/api/chat/sessions", { method: 'POST' });
}

export async function getGuestSession(sessionId: string, guestToken: string) {
  return apiFetch<{ guest_session_id: string; status: "active" | "claimed"; expires_at: string }>(
    "/api/chat/sessions/me",
    {
      headers: {
        "x-guest-session": sessionId,
        "x-guest-token": guestToken,
      },
    },
  );
}

// --- CHAT ---
export type ChatSource = {
  numero: number;
  document: string;
  page: number | null;
  etablissement: string;
  programme: string | null;
  score: number;
  extrait: string;
};

export type ChatReply = {
  answer: string;
  conversation_id: string;
  context_size: number;
  assistant_message_id: number;
  sources?: ChatSource[];
  rag_used?: boolean;
  needs_clarification?: boolean;
  clarification_questions?: string[];
  degraded?: boolean;
};

export async function sendMessage(sessionId: string, token: string, message: string, candidateToken?: string | null) {
  return apiFetch<ChatReply>("/api/chat", {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-guest-session': sessionId,
      'x-guest-token': token,
    },
    body: JSON.stringify({ message }),
  }, candidateToken);
}

export type FeedbackRating = "useful" | "not_useful";
export type FeedbackReasonCode = "incorrect" | "incomplete" | "irrelevant";
export type MessageFeedback = {
  rating: FeedbackRating;
  reason_code: FeedbackReasonCode | null;
  comment: string | null;
};

export type CandidateConversation = {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
};

export type CandidateConversationDetail = {
  id: string;
  title: string | null;
  messages: {
    id: number;
    role: string;
    content: string;
    created_at: string;
    feedback?: MessageFeedback | null;
    sources?: ChatSource[];
    clarification_questions?: string[];
    degraded?: boolean;
  }[];
};

export async function upsertMessageFeedback(
  messageId: number,
  payload: { rating: FeedbackRating; reason_code?: FeedbackReasonCode | null; comment?: string | null },
  token: string,
) {
  return apiFetch<{
    id: number;
    message_id: number;
    user_id: number;
    rating: FeedbackRating;
    reason_code: FeedbackReasonCode | null;
    comment: string | null;
    created_at: string;
    updated_at: string;
  }>(`/api/messages/${encodeURIComponent(String(messageId))}/feedback`, {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export async function getMyConversations(token: string) {
  return apiFetch<CandidateConversation[]>("/api/conversations", {}, token);
}

export async function getMyConversation(id: string, token: string) {
  return apiFetch<CandidateConversationDetail>(`/api/conversations/${encodeURIComponent(id)}`, {}, token);
}

// --- AUTHENTIFICATION ---
export async function login(email: string, password: string) {
  const formData = new URLSearchParams();
  formData.append('username', email);
  formData.append('password', password);

  return apiFetch<{ access_token: string; role?: string; user?: { id?: number; email: string; role: string; full_name?: string | null } }>("/api/auth/login", {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: formData.toString(),
  });
}

export async function getCurrentUser(token: string) {
  return apiFetch<{ id?: number; email: string; role: string; full_name?: string | null; user?: { id?: number; email: string; role: string; full_name?: string | null } }>("/api/auth/me", { method: "GET" }, token);
}

export async function logoutCurrentUser(token: string) {
  return apiFetch<{ message: string; invalidated: boolean }>("/api/auth/logout", { method: "POST" }, token);
}

export type AdminRole =
  | "candidate"
  | "responsable_nau"
  | "admin";

export type Formation = {
  id: number;
  nom: string;
  etablissement: string;
  niveau: string;
  description: string | null;
};

export type Specialite = {
  id: number;
  programme_id: number;
  nom: string;
  code: string;
  description: string | null;
  actif: boolean;
};

export type SpecialitePayload = {
  programme_id: number;
  nom: string;
  code: string;
  description?: string | null;
  actif?: boolean;
};

export type FormationPayload = {
  nom: string;
  etablissement: string;
  niveau: string;
  description?: string | null;
};

export type Programme = {
  id: number;
  etablissement: string;
  nom: string;
  niveau: string;
};

export type Tarif = {
  id: number;
  programme_id: number | null;
  programme_pedagogique_id: number | null;
  montant: number;
  devise: string;
  type_frais: string;
  description: string | null;
  annee_academique: string | null;
  modalite_paiement: string | null;
  statut_publication: string;
  date_debut_validite: string | null;
  date_fin_validite: string | null;
};

export type TarifPayload = {
  programme_id?: number | null;
  montant: number;
  devise: string;
  type_frais: string;
  description?: string | null;
  annee_academique: string;
  modalite_paiement?: string | null;
  statut_publication: string;
  date_debut_validite?: string | null;
  date_fin_validite?: string | null;
};

export type ConditionAdmission = {
  id: number;
  programme_id: number | null;
  programme_pedagogique_id: number | null;
  type_condition: string;
  description: string;
  valeur: string | null;
  obligatoire: boolean;
  actif: boolean;
  statut_publication: string;
  date_debut_validite: string | null;
  date_fin_validite: string | null;
};

export type ConditionAdmissionPayload = {
  statut_publication?: string;
  date_debut_validite?: string | null;
  date_fin_validite?: string | null;
  programme_id?: number | null;
  programme_pedagogique_id?: number | null;
  type_condition: string;
  description: string;
  valeur?: string | null;
  obligatoire?: boolean;
  actif?: boolean;
};

export type PreinscriptionStatus =
  | "draft"
  | "submitted"
  | "under_review"
  | "accepted"
  | "rejected";

export type Preinscription = {
  id: number;
  user_id: number;
  programme_id: number;
  specialite_id: number | null;
  academic_year: string;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  phone: string | null;
  nationality: string | null;
  education_level: string | null;
  origin_institution: string | null;
  motivation: string | null;
  status: PreinscriptionStatus;
  decision_comment: string | null;
  reviewed_by_user_id: number | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type PreinscriptionReviewDetail = Preinscription & {
  formation: {
    id: number;
    nom: string;
    etablissement: string | null;
    niveau: string | null;
  } | null;
  specialite: {
    id: number;
    programme_id: number;
    nom: string;
    code: string;
  } | null;
  documents_available: boolean;
  documents_unavailable_reason: string;
};

export type PreinscriptionPayload = {
  programme_id: number;
  specialite_id?: number | null;
  academic_year: string;
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  phone?: string | null;
  nationality?: string | null;
  education_level?: string | null;
  origin_institution?: string | null;
  motivation?: string | null;
};

export async function listFormations(token: string) {
  return apiFetch<Formation[]>(
    "/api/formations?skip=0&limit=500",
    { method: "GET" },
    token,
  );
}

export async function listSpecialites(programmeId: number | null | undefined, token: string) {
  const query = new URLSearchParams({ actif: "true", limit: "500" });
  if (programmeId !== null && programmeId !== undefined) {
    query.set("programme_id", String(programmeId));
  }
  return apiFetch<Specialite[]>(
    `/api/specialites?${query.toString()}`,
    { method: "GET" },
    token,
  );
}

export async function createSpecialite(payload: SpecialitePayload, token: string) {
  return apiFetch<Specialite>("/api/specialites", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function updateSpecialite(specialiteId: number, payload: Partial<SpecialitePayload>, token: string) {
  return apiFetch<Specialite>(`/api/specialites/${specialiteId}`, { method: "PUT", body: JSON.stringify(payload) }, token);
}

export async function deleteSpecialite(specialiteId: number, token: string) {
  return apiFetch<{ message?: string }>(`/api/specialites/${specialiteId}`, { method: "DELETE" }, token);
}

export async function createFormation(payload: FormationPayload, token: string) {
  return apiFetch<Formation>("/api/formations", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function updateFormation(formationId: number, payload: Partial<FormationPayload>, token: string) {
  return apiFetch<Formation>(`/api/formations/${formationId}`, { method: "PUT", body: JSON.stringify(payload) }, token);
}

export async function deleteFormation(formationId: number, token: string) {
  return apiFetch<{ message?: string }>(`/api/formations/${formationId}`, { method: "DELETE" }, token);
}

export async function listProgrammes(token: string) {
  return apiFetch<Programme[]>("/programmes", { method: "GET" }, token);
}

export async function listTarifs(token: string) {
  return apiFetch<Tarif[]>("/tarifs", { method: "GET" }, token);
}

// Administration : inclut les brouillons, les archives et les tarifs expirés.
export async function listAllTarifs(token: string) {
  return apiFetch<Tarif[]>("/api/tarifs?limit=500", { method: "GET" }, token);
}

export async function createTarif(payload: TarifPayload, token: string) {
  return apiFetch<Tarif>("/api/tarifs", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function updateTarif(tarifId: number, payload: Partial<TarifPayload>, token: string) {
  return apiFetch<Tarif>(`/api/tarifs/${tarifId}`, { method: "PUT", body: JSON.stringify(payload) }, token);
}

export async function deleteTarif(tarifId: number, token: string) {
  return apiFetch<{ detail?: string }>(`/api/tarifs/${tarifId}`, { method: "DELETE" }, token);
}

export async function listConditionsAdmission(token: string) {
  return apiFetch<ConditionAdmission[]>("/api/conditions-admission?actif=true&limit=500", { method: "GET" }, token);
}

export async function createConditionAdmission(payload: ConditionAdmissionPayload, token: string) {
  return apiFetch<ConditionAdmission>("/api/conditions-admission", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function updateConditionAdmission(conditionId: number, payload: Partial<ConditionAdmissionPayload>, token: string) {
  return apiFetch<ConditionAdmission>(`/api/conditions-admission/${conditionId}`, { method: "PUT", body: JSON.stringify(payload) }, token);
}

export async function deleteConditionAdmission(conditionId: number, token: string) {
  return apiFetch<{ message?: string }>(`/api/conditions-admission/${conditionId}`, { method: "DELETE" }, token);
}

export async function listMyPreinscriptions(token: string) {
  return apiFetch<Preinscription[]>(
    "/api/preinscriptions",
    { method: "GET" },
    token,
  );
}

export async function createPreinscription(
  payload: PreinscriptionPayload,
  token: string,
) {
  return apiFetch<Preinscription>(
    "/api/preinscriptions",
    { method: "POST", body: JSON.stringify(payload) },
    token,
  );
}

export async function updatePreinscription(
  preinscriptionId: number,
  payload: Partial<PreinscriptionPayload>,
  token: string,
) {
  return apiFetch<Preinscription>(
    `/api/preinscriptions/${encodeURIComponent(String(preinscriptionId))}`,
    { method: "PATCH", body: JSON.stringify(payload) },
    token,
  );
}

export async function submitPreinscription(
  preinscriptionId: number,
  token: string,
) {
  return apiFetch<Preinscription>(
    `/api/preinscriptions/${encodeURIComponent(String(preinscriptionId))}/submit`,
    { method: "POST" },
    token,
  );
}

export type PreinscriptionDecision = "accepted" | "rejected";

export async function listPreinscriptionsForReview(
  token: string,
  status: PreinscriptionStatus | "" = "submitted",
) {
  const query = status ? `?status_filter=${encodeURIComponent(status)}` : "";
  return apiFetch<Preinscription[]>(
    `/api/preinscriptions/review${query}`,
    { method: "GET" },
    token,
  );
}

const REVIEW_STATUSES = ["submitted", "under_review", "accepted", "rejected"] as const;
const REVIEW_PAGE_SIZE = 100;

/** Tous les dossiers déposés (hors brouillons), en parcourant chaque page de l'API. */
export async function listAllPreinscriptionsForReview(token: string) {
  const parStatut = await Promise.all(
    REVIEW_STATUSES.map(async (status) => {
      const items: Preinscription[] = [];
      for (;;) {
        const page = await apiFetch<Preinscription[]>(
          `/api/preinscriptions/review?status_filter=${status}&skip=${items.length}&limit=${REVIEW_PAGE_SIZE}`,
          { method: "GET" },
          token,
        );
        items.push(...page);
        if (page.length < REVIEW_PAGE_SIZE) return items;
      }
    }),
  );
  return parStatut
    .flat()
    .sort((a, b) => b.created_at.localeCompare(a.created_at) || b.id - a.id);
}

export async function getPreinscriptionForReview(
  preinscriptionId: number,
  token: string,
) {
  return apiFetch<PreinscriptionReviewDetail>(
    `/api/preinscriptions/review/${encodeURIComponent(String(preinscriptionId))}`,
    { method: "GET" },
    token,
  );
}

export async function decidePreinscription(
  preinscriptionId: number,
  decision: PreinscriptionDecision,
  comment: string | null,
  token: string,
) {
  return apiFetch<Preinscription>(
    `/api/preinscriptions/review/${preinscriptionId}/decision`,
    {
      method: "PUT",
      body: JSON.stringify({ decision, comment }),
    },
    token,
  );
}

export type AdminUser = {
  id: number;
  email: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
};

export type AdminAuditEvent = {
  id: number;
  actor_email: string;
  action: string;
  target_email: string | null;
  description: string;
  details: Record<string, string> | null;
  status: "success" | "failure";
  created_at: string;
};

export type AdminAuditEventFilters = {
  page?: number;
  page_size?: number;
  action?: string;
  status?: "success" | "failure";
  date_from?: string;
  date_to?: string;
  actor_email?: string;
  target_email?: string;
};

export type AdminAuditEventsPage = {
  items: AdminAuditEvent[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

export type AdminUserCreate = {
  email: string;
  password: string;
  full_name: string | null;
  role: Exclude<AdminRole, "candidate">;
};

export async function listAdminUsers(token: string) {
  return apiFetch<AdminUser[]>("/api/admin/users", { method: "GET" }, token);
}

export async function listAdminAuditEvents(
  filters: AdminAuditEventFilters,
  token: string,
) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") {
      searchParams.set(key, String(value));
    }
  }
  return apiFetch<AdminAuditEventsPage>(
    `/api/admin/audit-events?${searchParams.toString()}`,
    { method: "GET" },
    token,
  );
}

export async function createAdminUser(payload: AdminUserCreate, token: string) {
  return apiFetch<AdminUser>("/api/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export async function updateAdminUserRole(
  userId: number,
  role: AdminRole,
  token: string,
) {
  return apiFetch<{ id: number; role: string }>(
    `/api/admin/users/${encodeURIComponent(String(userId))}/role`,
    { method: "PATCH", body: JSON.stringify({ role }) },
    token,
  );
}

export async function updateAdminUserStatus(
  userId: number,
  isActive: boolean,
  token: string,
) {
  return apiFetch<{ id: number; is_active: boolean }>(
    `/api/admin/users/${encodeURIComponent(String(userId))}/status`,
    { method: "PATCH", body: JSON.stringify({ is_active: isActive }) },
    token,
  );
}

// --- FEEDBACK ANALYTICS (FB-03 Task 1) ---
export type FeedbackAnalyticsSummary = {
  total: number;
  useful: number;
  not_useful: number;
  reasons: Record<FeedbackReasonCode, number>;
};

export type FeedbackAnalyticsTrendPoint = {
  date: string;
  total: number;
  useful: number;
  not_useful: number;
};

export type FeedbackAnalyticsTrendResponse = {
  trend: FeedbackAnalyticsTrendPoint[];
};

export type FeedbackAnalyticsReasonsResponse = {
  reasons: Record<FeedbackReasonCode, number>;
};

export async function getFeedbackAnalyticsSummary(token: string) {
  return apiFetch<FeedbackAnalyticsSummary>(
    "/api/admin/feedback-analytics/summary",
    { method: "GET" },
    token,
  );
}

export async function getFeedbackAnalyticsTrend(token: string) {
  return apiFetch<FeedbackAnalyticsTrendResponse>(
    "/api/admin/feedback-analytics/trend",
    { method: "GET" },
    token,
  );
}

export async function getFeedbackAnalyticsReasons(token: string) {
  return apiFetch<FeedbackAnalyticsReasonsResponse>(
    "/api/admin/feedback-analytics/reasons",
    { method: "GET" },
    token,
  );
}

// --- FEEDBACK ANALYSES (FB-03 Task 2) ---
export type FeedbackAnalysisRunStatus =
  | "pending"
  | "running"
  | "completed"
  | "completed_with_errors"
  | "failed";

export type FeedbackAnalysisItemStatus =
  | "pending"
  | "analyzed"
  | "failed"
  | "skipped";

export type FeedbackAnalysisItemRead = {
  id: number;
  run_id: number;
  source_feedback_id: number;
  source_message_id: number;
  source_conversation_id: string;
  status: FeedbackAnalysisItemStatus;
  reason_code: string | null;
  candidate_comment: string | null;
  assistant_message_content: string | null;
  context_messages_json: Record<string, unknown>[] | null;
  ai_category: string | null;
  problem_summary: string | null;
  improvement_suggestion: string | null;
  error_message: string | null;
  source_feedback_updated_at: string;
  analyzed_at: string | null;
  created_at: string;
};

export type FeedbackAnalysisRunRead = {
  id: number;
  status: FeedbackAnalysisRunStatus;
  triggered_by_user_id: number | null;
  model_name: string;
  prompt_version: string;
  input_feedback_count: number;
  analyzed_count: number;
  failed_count: number;
  skipped_count: number;
  global_summary: string | null;
  global_recommendations_json: string[] | null;
  recurring_problems_json: Record<string, unknown>[] | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type FeedbackAnalysisRunDetail = FeedbackAnalysisRunRead & {
  items: FeedbackAnalysisItemRead[];
};

export type FeedbackAnalysisRunListResponse = {
  items: FeedbackAnalysisRunRead[];
  total: number;
};

export async function listFeedbackAnalysisRuns(token: string) {
  return apiFetch<FeedbackAnalysisRunListResponse>(
    "/api/admin/feedback-analyses/runs",
    { method: "GET" },
    token,
  );
}

export async function getFeedbackAnalysisRun(runId: number, token: string) {
  return apiFetch<FeedbackAnalysisRunDetail>(
    `/api/admin/feedback-analyses/runs/${encodeURIComponent(String(runId))}`,
    { method: "GET" },
    token,
  );
}

// --- OUTILS DE L'AGENT (SA-67) ---
export type AgentToolRole = "visiteur" | "candidate";

export type AgentTool = {
  name: string;
  description: string;
  mutates: boolean;
  enabled: boolean;
  roles: AgentToolRole[];
  max_calls_per_hour: number;
  customized: boolean;
  updated_at: string | null;
  updated_by_email: string | null;
};

export type AgentToolSettings = {
  enabled: boolean;
  roles: AgentToolRole[];
  max_calls_per_hour: number;
};

export type AgentToolCall = {
  id: number;
  created_at: string;
  tool_name: string;
  role: string;
  decision: string;
  duration_ms: number;
  conversation_id: string | null;
  arguments: Record<string, string> | null;
};

export type AgentToolJournal = {
  items: AgentToolCall[];
  decisions: Record<string, number>;
};

export async function listAgentTools(token: string) {
  return apiFetch<AgentTool[]>("/api/admin/agent-tools", { method: "GET" }, token);
}

export async function updateAgentTool(name: string, settings: AgentToolSettings, token: string) {
  return apiFetch<AgentTool>(
    `/api/admin/agent-tools/${encodeURIComponent(name)}`,
    { method: "PUT", body: JSON.stringify(settings) },
    token,
  );
}

export async function getAgentToolJournal(
  filters: { tool_name?: string; limit?: number },
  token: string,
) {
  const searchParams = new URLSearchParams();
  if (filters.tool_name) searchParams.set("tool_name", filters.tool_name);
  if (filters.limit) searchParams.set("limit", String(filters.limit));
  const query = searchParams.toString();
  return apiFetch<AgentToolJournal>(
    `/api/admin/agent-tools/journal${query ? `?${query}` : ""}`,
    { method: "GET" },
    token,
  );
}

// --- INSCRIPTION ---
export async function register(email: string, password: string, fullName: string) {
  const res = await fetch(`${API_URL}/api/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, full_name: fullName }),
  });
  
  const data: unknown = await res.json();
  
  if (!res.ok) {
    throw new Error(getApiErrorMessage(data, "Erreur lors de l'inscription"));
  }
  return data;
}
// --- CLAIM (Rattachement) ---
export async function claimSession(sessionId: string, guestToken: string, jwtToken: string) {
  return apiFetch<{ status: string; guest_session_id: string; conversation_ids: string[] }>(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}/claim`,
    {
      method: 'POST',
      body: JSON.stringify({ guest_token: guestToken, consent: true }),
    },
    jwtToken,
  );
}

// --- AGENT ACCOMPAGNATEUR (SA-76) ---
export type CompanionState =
  | "collecting"
  | "awaiting_confirmation"
  | "submitted"
  | "appointment_selecting"
  | "appointment_awaiting_confirmation"
  | "appointment_booked"
  | "appointment_unavailable"
  | "appointment_cancelled";

export type AppointmentSlot = {
  id: number;
  responsable_user_id: number;
  starts_at: string;
  ends_at: string;
  location: string | null;
  is_available: boolean;
  created_at: string;
  updated_at: string;
};

export type AppointmentItem = {
  id: number;
  slot_id: number;
  candidate_user_id: number;
  status: "pending" | "confirmed" | "cancelled";
  notes: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
};

export type CandidateAppointment = AppointmentItem & {
  starts_at: string;
  ends_at: string;
  location: string | null;
};

export type ResponsableAppointment = AppointmentItem & {
  starts_at: string;
  ends_at: string;
  location: string | null;
  candidate_name: string;
  candidate_email: string;
};

export type CompanionChatRequest = {
  conversation_id?: string | null;
  message?: string | null;
  programme_id?: number | null;
  academic_year?: string | null;
  updates?: Record<string, unknown> | null;
  confirm?: boolean;
  confirmation_token?: string | null;
  list_slots?: boolean;
  selected_slot_id?: number | null;
  appointment_notes?: string | null;
  cancel_appointment?: boolean;
};

export type ProgrammeCandidate = {
  id: number;
  nom: string;
  etablissement: string;
  niveau: string;
};

export type CompanionChatResponse = {
  conversation_id: string;
  state: CompanionState;
  reply: string;
  collected_data: Record<string, unknown>;
  missing_fields: string[];
  summary: Record<string, unknown> | null;
  confirmation_token: string | null;
  preinscription_id: number | null;
  available_slots?: AppointmentSlot[];
  selected_slot?: AppointmentSlot | null;
  appointment_id?: number | null;
  appointment?: AppointmentItem | null;
  programme_name?: string | null;
  programme_candidates?: ProgrammeCandidate[];
};

export type CompanionResumeResponse = {
  conversation_id: string;
  state: CompanionState;
  messages: CandidateConversationDetail["messages"];
  collected_data: Record<string, unknown>;
  missing_fields: string[];
  summary: Record<string, unknown> | null;
  confirmation_token: string | null;
  preinscription_id: number | null;
  available_slots?: AppointmentSlot[];
  selected_slot?: AppointmentSlot | null;
  appointment_id?: number | null;
  appointment?: AppointmentItem | null;
  programme_name?: string | null;
  programme_candidates?: ProgrammeCandidate[];
};

export async function getLatestCompanionConversation(
  jwtToken: string | null | undefined,
): Promise<CompanionResumeResponse | null> {
  return apiFetch<CompanionResumeResponse | null>(
    "/api/companion/conversations/latest",
    { method: "GET" },
    jwtToken,
  );
}

export async function sendCompanionMessage(
  payload: CompanionChatRequest,
  jwtToken: string | null | undefined,
): Promise<CompanionChatResponse> {
  return apiFetch<CompanionChatResponse>(
    "/api/companion/chat",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    jwtToken,
  );
}

// --- RENDEZ-VOUS RESPONSABLE NAU (SA-75) ---
export async function getResponsableAppointmentSlots(
  jwtToken: string | null | undefined,
): Promise<AppointmentSlot[]> {
  return apiFetch<AppointmentSlot[]>(
    "/api/appointments/review",
    { method: "GET" },
    jwtToken,
  );
}

export async function getResponsableAppointments(
  jwtToken: string | null | undefined,
  filters?: {
    status?: AppointmentItem["status"];
    date_from?: string;
    date_to?: string;
  },
): Promise<ResponsableAppointment[]> {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);
  const query = params.toString();
  return apiFetch<ResponsableAppointment[]>(
    `/api/appointments/review/appointments${query ? `?${query}` : ""}`,
    { method: "GET" },
    jwtToken,
  );
}

export async function updateResponsableAppointmentSlot(
  slotId: number,
  payload: {
    starts_at?: string;
    ends_at?: string;
    location?: string | null;
    is_available?: boolean;
  },
  jwtToken: string | null | undefined,
): Promise<AppointmentSlot> {
  return apiFetch<AppointmentSlot>(
    `/api/appointments/review/slots/${slotId}`,
    { method: "PATCH", body: JSON.stringify(payload) },
    jwtToken,
  );
}

export async function createAppointmentSlot(
  payload: { starts_at: string; ends_at: string; location?: string | null },
  jwtToken: string | null | undefined,
): Promise<AppointmentSlot> {
  return apiFetch<AppointmentSlot>(
    "/api/appointments/slots",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    jwtToken,
  );
}

export async function confirmResponsableAppointment(
  appointmentId: number,
  jwtToken: string | null | undefined,
): Promise<AppointmentItem> {
  return apiFetch<AppointmentItem>(
    `/api/appointments/review/${appointmentId}/confirm`,
    { method: "PUT" },
    jwtToken,
  );
}

export async function cancelResponsableAppointment(
  appointmentId: number,
  jwtToken: string | null | undefined,
): Promise<AppointmentItem> {
  return apiFetch<AppointmentItem>(
    `/api/appointments/review/${appointmentId}/cancel`,
    { method: "PUT" },
    jwtToken,
  );
}

export async function listCandidateAppointments(
  jwtToken: string | null | undefined,
): Promise<CandidateAppointment[]> {
  return apiFetch<CandidateAppointment[]>(
    "/api/appointments",
    { method: "GET" },
    jwtToken,
  );
}

export async function listAvailableAppointmentSlots(
  jwtToken: string | null | undefined,
): Promise<AppointmentSlot[]> {
  return apiFetch<AppointmentSlot[]>(
    "/api/appointments/slots/available",
    { method: "GET" },
    jwtToken,
  );
}

export async function bookCandidateAppointment(
  payload: { slot_id: number; notes?: string | null },
  jwtToken: string | null | undefined,
): Promise<AppointmentItem> {
  return apiFetch<AppointmentItem>(
    "/api/appointments",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    jwtToken,
  );
}

export async function cancelCandidateAppointment(
  appointmentId: number,
  jwtToken: string | null | undefined,
): Promise<AppointmentItem> {
  return apiFetch<AppointmentItem>(
    `/api/appointments/${encodeURIComponent(String(appointmentId))}/cancel`,
    { method: "POST" },
    jwtToken,
  );
}

// --- ÉQUIVALENCES ACADÉMIQUES (SA-70/71/72) ---
export type EquivalenceRequestStatus =
  | "draft"
  | "processing"
  | "review_required"
  | "submitted"
  | "cancelled"
  | "completed";

export type EquivalenceRequestCreate = {
  origin_institution: string;
  origin_country: string;
  origin_degree: string;
  origin_level: string;
  graduation_year: number | null;
};

export type EquivalenceRequest = EquivalenceRequestCreate & {
  id: number;
  status: EquivalenceRequestStatus;
  created_at: string;
  updated_at: string;
};

export type EquivalenceDocument = {
  id: number;
  request_id: number;
  document_type: "transcript" | "course_description";
  original_filename: string;
  size_bytes: number;
  mime_type: string;
  sha256: string;
  status: "uploaded" | "processing" | "extracted" | "failed" | "rejected";
  created_at: string;
  updated_at: string;
};

export type ExtractedCourse = {
  id: number;
  document_id: number;
  course_name: string | null;
  course_code: string | null;
  credits: number | null;
  hours: number | null;
  grade: number | null;
  description: string | null;
  competencies: string[];
  correction_status: "pending" | "corrected" | "confirmed";
  created_at: string;
  updated_at: string;
};

export type ExtractedCourseUpdate = Partial<
  Pick<
    ExtractedCourse,
    | "course_name"
    | "course_code"
    | "credits"
    | "hours"
    | "grade"
    | "description"
    | "competencies"
  >
>;

export type ProgrammePedagogique = {
  id: number;
  programme_id: number;
  specialite_id: number | null;
  nom: string;
  annee_academique: string;
  niveau_etude: string;
  description: string | null;
  actif: boolean;
  created_at: string | null;
  updated_at: string | null;
};

export type EquivalenceComparison = {
  request_id: number;
  programme_pedagogique_id: number;
  programme_name: string;
  academic_year: string | null;
  status:
    | "compared"
    | "no_candidate_courses"
    | "insufficient_candidate_data"
    | "insufficient_catalogue";
  overall_score: number | null;
  candidate_course_count: number;
  official_course_count: number;
  matched_count: number;
  partial_count: number;
  missing_count: number;
  comparisons: {
    official_course_id: number;
    official_course_code: string | null;
    official_course_name: string;
    official_credits: number | null;
    official_hours: number | null;
    candidate_course_id: number | null;
    candidate_course_code: string | null;
    candidate_course_name: string | null;
    candidate_credits: number | null;
    candidate_hours: number | null;
    closest_candidate_course_id: number | null;
    status: "matched" | "partial" | "missing" | "insufficient_data";
    score: number | null;
    closest_candidate_score: number | null;
    closest_candidate_content_score: number | null;
    criteria: {
      criterion: "content" | "competencies" | "credits" | "hours";
      score: number | null;
      base_weight: number;
      effective_weight: number;
      explanation: string;
    }[];
    explanation: string;
  }[];
  unmatched_candidate_courses: {
    candidate_course_id: number;
    course_code: string | null;
    course_name: string | null;
    credits: number | null;
    hours: number | null;
    correction_status: string | null;
  }[];
  incomplete_candidate_courses: {
    candidate_course_id: number;
    course_code: string | null;
    course_name: string | null;
    credits: number | null;
    hours: number | null;
    correction_status: string | null;
  }[];
  criterion_weights: Record<
    "content" | "competencies" | "credits" | "hours",
    number
  >;
  methodology: string;
  warnings: string[];
  decision_notice: string;
};

export type EquivalenceReportSummary = {
  id: number;
  request_id: number;
  programme_pedagogique_id: number;
  programme_name: string;
  academic_year: string | null;
  comparison_status: EquivalenceComparison["status"];
  overall_score: number | null;
  status: "à examiner" | "validé" | "refusé";
  generated_at: string;
  decision_by_user_id: number | null;
  decision_at: string | null;
  decision_comment: string | null;
};

export type EquivalenceReport = EquivalenceReportSummary & {
  comparison: EquivalenceComparison;
  decision_history: {
    id: number;
    reviewer_user_id: number | null;
    reviewer_name: string;
    previous_status: EquivalenceReportSummary["status"];
    decision: "validé" | "refusé";
    comment: string | null;
    created_at: string;
  }[];
};

export type EquivalenceReviewRequestSummary = EquivalenceRequest & {
  candidate_user_id: number;
  candidate_name: string;
  candidate_email: string;
  report_count: number;
};

export type EquivalenceReviewRequest = EquivalenceReviewRequestSummary & {
  documents: EquivalenceDocument[];
  courses: ExtractedCourse[];
  reports: EquivalenceReportSummary[];
};

export async function listEquivalenceRequests(token: string) {
  return apiFetch<EquivalenceRequest[]>(
    "/api/equivalences",
    { method: "GET" },
    token,
  );
}

export async function createEquivalenceRequest(
  payload: EquivalenceRequestCreate,
  token: string,
) {
  return apiFetch<EquivalenceRequest>(
    "/api/equivalences",
    { method: "POST", body: JSON.stringify(payload) },
    token,
  );
}

export async function getEquivalenceRequest(
  requestId: number,
  token: string,
) {
  return apiFetch<EquivalenceRequest>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}`,
    { method: "GET" },
    token,
  );
}

export async function uploadEquivalenceDocument(
  requestId: number,
  documentType: EquivalenceDocument["document_type"],
  file: File,
  token: string,
) {
  const body = new FormData();
  body.append("document_type", documentType);
  body.append("file", file);
  return apiFetch<EquivalenceDocument>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/documents`,
    { method: "POST", body },
    token,
  );
}

export async function listExtractedCourses(
  requestId: number,
  token: string,
) {
  return apiFetch<ExtractedCourse[]>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/courses`,
    { method: "GET" },
    token,
  );
}

export async function updateExtractedCourse(
  requestId: number,
  courseId: number,
  payload: ExtractedCourseUpdate,
  token: string,
) {
  return apiFetch<ExtractedCourse>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/courses/${encodeURIComponent(String(courseId))}`,
    { method: "PATCH", body: JSON.stringify(payload) },
    token,
  );
}

export async function listProgrammesPedagogiques(
  token: string,
) {
  const search = new URLSearchParams({
    actif: "true",
    skip: "0",
    limit: "500",
  });
  return apiFetch<ProgrammePedagogique[]>(
    `/api/programmes-pedagogiques?${search.toString()}`,
    { method: "GET" },
    token,
  );
}

export async function compareEquivalenceRequest(
  requestId: number,
  programmePedagogiqueId: number,
  token: string,
) {
  return apiFetch<EquivalenceComparison>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/compare`,
    {
      method: "POST",
      body: JSON.stringify({
        programme_pedagogique_id: programmePedagogiqueId,
      }),
    },
    token,
  );
}

export async function createEquivalenceReport(
  requestId: number,
  programmePedagogiqueId: number,
  token: string,
) {
  return apiFetch<EquivalenceReport>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/reports`,
    {
      method: "POST",
      body: JSON.stringify({
        programme_pedagogique_id: programmePedagogiqueId,
      }),
    },
    token,
  );
}

export async function listEquivalenceReports(
  requestId: number,
  token: string,
) {
  return apiFetch<EquivalenceReportSummary[]>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/reports`,
    { method: "GET" },
    token,
  );
}

export async function getEquivalenceReport(
  requestId: number,
  reportId: number,
  token: string,
) {
  return apiFetch<EquivalenceReport>(
    `/api/equivalences/${encodeURIComponent(String(requestId))}/reports/${encodeURIComponent(String(reportId))}`,
    { method: "GET" },
    token,
  );
}

export async function listEquivalenceRequestsForReview(
  token: string,
  filters: { status?: string; candidateSearch?: string } = {},
) {
  const search = new URLSearchParams();
  if (filters.status) search.set("status", filters.status);
  if (filters.candidateSearch?.trim()) {
    search.set("candidate_search", filters.candidateSearch.trim());
  }
  const query = search.toString();
  return apiFetch<EquivalenceReviewRequestSummary[]>(
    `/api/equivalences/review/requests${query ? `?${query}` : ""}`,
    { method: "GET" },
    token,
  );
}

export async function getEquivalenceRequestForReview(
  requestId: number,
  token: string,
) {
  return apiFetch<EquivalenceReviewRequest>(
    `/api/equivalences/review/requests/${encodeURIComponent(String(requestId))}`,
    { method: "GET" },
    token,
  );
}

export async function getEquivalenceReportForReview(
  reportId: number,
  token: string,
) {
  return apiFetch<EquivalenceReport>(
    `/api/equivalences/review/reports/${encodeURIComponent(String(reportId))}`,
    { method: "GET" },
    token,
  );
}

export async function decideEquivalenceReport(
  reportId: number,
  decision: "validé" | "refusé",
  comment: string | null,
  token: string,
) {
  return apiFetch<EquivalenceReport>(
    `/api/equivalences/review/reports/${encodeURIComponent(String(reportId))}/decision`,
    {
      method: "PUT",
      body: JSON.stringify({ decision, comment }),
    },
    token,
  );
}

// --- CATALOGUE PUBLIC (SA-86) : lecture sans authentification ---
export type Matiere = {
  id: number;
  programme_pedagogique_id: number;
  nom: string;
  code: string | null;
  description: string | null;
  semestre: number | null;
  coefficient: number | null;
  volume_horaire: number | null;
  credits: number | null;
  actif: boolean;
};

export async function getFormation(id: number | string, token?: string | null) {
  return apiFetch<Formation>(`/api/formations/${encodeURIComponent(String(id))}`, { method: "GET" }, token);
}

export async function listPublicFormations(token?: string | null) {
  return apiFetch<Formation[]>("/api/formations?skip=0&limit=500", { method: "GET" }, token);
}

export async function listPublicSpecialites(programmeId: number, token?: string | null) {
  const query = new URLSearchParams({ actif: "true", limit: "500", programme_id: String(programmeId) });
  return apiFetch<Specialite[]>(`/api/specialites?${query.toString()}`, { method: "GET" }, token);
}

export async function listPublicProgrammesPedagogiques(programmeId: number, token?: string | null) {
  const query = new URLSearchParams({ actif: "true", skip: "0", limit: "500", programme_id: String(programmeId) });
  return apiFetch<ProgrammePedagogique[]>(`/api/programmes-pedagogiques?${query.toString()}`, { method: "GET" }, token);
}

export async function listPublicMatieres(programmePedagogiqueId: number, token?: string | null) {
  const query = new URLSearchParams({
    actif: "true", skip: "0", limit: "500", programme_pedagogique_id: String(programmePedagogiqueId),
  });
  return apiFetch<Matiere[]>(`/api/matieres?${query.toString()}`, { method: "GET" }, token);
}

export async function listPublicConditions(programmeId?: number, token?: string | null) {
  const query = new URLSearchParams({ actif: "true", limit: "500" });
  if (programmeId !== undefined) query.set("programme_id", String(programmeId));
  return apiFetch<ConditionAdmission[]>(`/api/conditions-admission?${query.toString()}`, { method: "GET" }, token);
}

export async function listPublicTarifs(token?: string | null) {
  return apiFetch<Tarif[]>("/tarifs", { method: "GET" }, token);
}

// --- ORIENTATION (SA-87) ---
export type OrientationPayload = {
  diplome?: string | null;
  specialite?: string | null;
  niveau_etudes?: string | null;
  etablissement_origine?: string | null;
  competences?: string | null;
  objectifs_academiques?: string | null;
  objectifs_professionnels?: string | null;
  domaine_souhaite?: string | null;
};

export type CandidateOrientationProfile = { [K in keyof Required<OrientationPayload>]: string | null };

export type OrientationCondition = {
  type_condition: string;
  description: string;
  valeur: string | null;
  obligatoire: boolean;
};

export type OrientationRecommendation = {
  formation_id: number;
  nom: string;
  etablissement: string;
  niveau: string;
  description: string | null;
  score: number | null;
  reasons: string[];
  matched_terms: string[];
  prerequisites: OrientationCondition[];
  gaps: string[];
};

export type OrientationResult = {
  recommendations: OrientationRecommendation[];
  follow_up_questions: string[];
  message: string | null;
  method: string;
};

export type OrientationChatProfile = {
  available: boolean;
  diplome: string | null;
  domaine_souhaite: string | null;
  moyenne: number | null;
  source_conversation_id: string | null;
};

export async function requestOrientation(payload: OrientationPayload, token: string) {
  return apiFetch<OrientationResult>(
    "/api/orientation/recommendations",
    { method: "POST", body: JSON.stringify(payload) },
    token,
  );
}

export async function getCandidateOrientationProfile(token: string) {
  return apiFetch<CandidateOrientationProfile>("/api/orientation/profile", { method: "GET" }, token);
}

export async function saveCandidateOrientationProfile(payload: OrientationPayload, token: string) {
  return apiFetch<CandidateOrientationProfile>(
    "/api/orientation/profile",
    { method: "PUT", body: JSON.stringify(payload) },
    token,
  );
}

export async function getOrientationChatProfile(token: string) {
  return apiFetch<OrientationChatProfile>("/api/orientation/chat-profile", { method: "GET" }, token);
}

// --- RAPPORT D'ENTRETIEN DU CANDIDAT ---
export type CandidateEvaluationStatus = "in_progress" | "awaiting_evaluation" | "evaluated";

export type CandidateInterviewSummary = {
  session_id: number;
  status: string;
  evaluation_status: CandidateEvaluationStatus;
  report_available: boolean;
  total_questions: number;
  started_at: string;
  completed_at: string | null;
};

export type CandidateInterviewReport = {
  session_id: number;
  status: string;
  evaluation_status: CandidateEvaluationStatus;
  report_available: boolean;
  message: string;
  interview_date: string;
  completed_at: string | null;
  total_questions: number;
  answered_questions: number;
  overall_score: number | null;
  max_score: number | null;
  criteria: { name: string; score: number; max_score: number; comment: string | null }[];
  strengths: string | null;
  areas_for_improvement: string | null;
  comments: string | null;
  generated_at: string | null;
};

export async function listMyInterviews(token: string) {
  return apiFetch<CandidateInterviewSummary[]>("/api/interview/my/sessions", { method: "GET" }, token);
}

export async function getMyInterviewReport(sessionId: number | string, token: string) {
  return apiFetch<CandidateInterviewReport>(
    `/api/interview/my/sessions/${encodeURIComponent(String(sessionId))}/report`,
    { method: "GET" },
    token,
  );
}

// ==========================================
// GESTION DOCUMENTAIRE
// ==========================================

export type DocumentResponse = {
  id: number;
  filename: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  programme_id: number;
  programme_pedagogique_id: number | null;
  current_version: number;
  indexed_version: number | null;
  status: string;
  indexing_error: string | null;
  uploaded_by: number | null;
  created_at: string;
  updated_at: string;
};

export async function listDocuments(token: string) {
  return apiFetch<DocumentResponse[]>(
    "/api/documents/?skip=0&limit=100",
    { method: "GET" },
    token,
  );
}

export type IndexationSuivi = {
  total_documents: number;
  a_jour: number;
  en_attente: number;
  en_echec: number;
  chunks_actifs: number;
  derniere_indexation: string | null;
  documents: {
    document_id: number;
    chunks_actifs: number;
    derniere_indexation: string | null;
  }[];
};

export async function getIndexationSuivi(token: string) {
  return apiFetch<IndexationSuivi>(
    "/api/documents/indexation",
    { method: "GET" },
    token,
  );
}

export async function uploadDocument(
  file: File,
  etablissement: string,
  programmeId: number,
  token: string,
  programmePedagogiqueId?: number,
) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("etablissement", etablissement);
  formData.append("programme_id", String(programmeId));

  if (programmePedagogiqueId !== undefined) {
    formData.append(
      "programme_pedagogique_id",
      String(programmePedagogiqueId),
    );
  }

  return apiFetch<DocumentResponse>(
    "/api/documents/upload",
    { method: "POST", body: formData },
    token,
  );
}

export async function uploadDocumentVersion(
  documentId: number,
  file: File,
  token: string,
) {
  const formData = new FormData();
  formData.append("file", file);

  return apiFetch<DocumentResponse>(
    `/api/documents/${documentId}/versions`,
    { method: "POST", body: formData },
    token,
  );
}

export async function reindexDocument(
  documentId: number,
  token: string,
) {
  return apiFetch<DocumentResponse>(
    `/api/documents/${documentId}/reindex`,
    { method: "POST" },
    token,
  );
}

export async function deleteDocument(
  documentId: number,
  token: string,
) {
  return apiFetch<void>(
    `/api/documents/${documentId}`,
    { method: "DELETE" },
    token,
  );
}

// =====================================================================
// Innovation : notifications intelligentes du candidat
// =====================================================================

export type NotificationPriority = "haute" | "moyenne" | "basse";

export type CandidateNotificationType =
  | "dossier_incomplet"
  | "document_manquant"
  | "rappel"
  | "decision"
  | "information";

export type CandidateNotification = {
  id: string;
  type: CandidateNotificationType;
  priorite: NotificationPriority;
  titre: string;
  message: string;
  action: { libelle: string; lien: string } | null;
};

export type CandidateNotifications = {
  notifications: CandidateNotification[];
  compteur: Record<NotificationPriority | "total", number>;
  conseil: { message: string; source: "ia" | "regles" };
};

export async function getCandidateNotifications(token: string) {
  return apiFetch<CandidateNotifications>(
    "/api/candidate/notifications",
    { method: "GET" },
    token,
  );
}
