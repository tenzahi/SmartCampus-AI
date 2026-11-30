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

export async function apiFetch<T = unknown>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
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
export async function sendMessage(sessionId: string, token: string, message: string, candidateToken?: string | null) {
  return apiFetch<{ answer: string; conversation_id: string; context_size: number }>("/api/chat", {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-guest-session': sessionId,
      'x-guest-token': token,
    },
    body: JSON.stringify({ message }),
  }, candidateToken);
}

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
  }[];
};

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

export type AdminRole = "candidate" | "responsable_nau" | "admin";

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
  role: "responsable_nau" | "admin";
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