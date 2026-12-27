/**
 * Redirection après connexion (connexion progressive, SA-84).
 * Seuls les chemins internes de l'espace candidat sont acceptés : aucune
 * redirection ouverte vers un site externe n'est possible.
 */
const ALLOWED_PREFIX = "/candidate/";

export function sanitizeNext(value: string | null | undefined): string | null {
  if (!value) return null;
  if (!value.startsWith(ALLOWED_PREFIX) || value.includes("\\") || /[\u0000-\u001f]/.test(value)) return null;
  try {
    // URL normalizes dot segments before we check the destination. This also
    // rejects encoded traversal that could otherwise escape /candidate/.
    const parsed = new URL(value, "https://smartcampus.invalid");
    if (parsed.origin !== "https://smartcampus.invalid") return null;
    if (!parsed.pathname.startsWith(ALLOWED_PREFIX) || parsed.pathname.startsWith("//")) return null;
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return null;
  }
}

export function buildLoginHref(next: string | null | undefined, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams(extra);
  const safe = sanitizeNext(next);
  if (safe) params.set("next", safe);
  const query = params.toString();
  return query ? `/login?${query}` : "/login";
}

export function buildRegisterHref(next: string | null | undefined): string {
  const safe = sanitizeNext(next);
  return safe ? `/register?next=${encodeURIComponent(safe)}` : "/register";
}
