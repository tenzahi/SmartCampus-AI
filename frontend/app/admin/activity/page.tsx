"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import {
  AdminAuditEvent,
  AdminAuditEventFilters,
  AdminAuditEventsPage,
  listAdminAuditEvents,
} from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import {
  AdminBadge,
  AdminEmptyState,
  AdminNotice,
  AdminPageHeader,
  AdminPanel,
  AdminSkeleton,
} from "@/components/admin/AdminUI";

const PAGE_SIZE = 20;

const actionOptions = [
  { value: "auth.login", label: "Connexion administrateur" },
  { value: "auth.logout", label: "Déconnexion administrateur" },
  { value: "user.created", label: "Création de compte" },
  { value: "user.role_changed", label: "Changement de rôle" },
  { value: "user.deactivated", label: "Désactivation de compte" },
  { value: "user.reactivated", label: "Réactivation de compte" },
  { value: "agent_tool.updated", label: "Réglage d’un outil de l’agent" },
];

const actionLabels = Object.fromEntries(
  actionOptions.map(({ value, label }) => [value, label]),
) as Record<string, string>;

const roleLabels: Record<string, string> = {
  candidate: "Candidat",
  responsable_nau: "Responsable NAU",
  admin: "Administrateur",
};

const emptyDraft = {
  action: "",
  status: "",
  dateFrom: "",
  dateTo: "",
  actorEmail: "",
  targetEmail: "",
};

type ActivityFilterDraft = typeof emptyDraft;
type ActivityFilters = Omit<AdminAuditEventFilters, "page" | "page_size">;

function toApiDate(value: string, endOfDay = false) {
  if (!value) return undefined;
  const date = new Date(`${value}T${endOfDay ? "23:59:59.999" : "00:00:00"}`);
  return date.toISOString();
}

function formatDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Paris",
  }).format(date);
}

function actionLabel(action: string) {
  return actionLabels[action] ?? action;
}

function actionTone(action: string): "indigo" | "emerald" | "amber" | "rose" | "slate" {
  if (action === "user.created" || action === "user.reactivated") return "emerald";
  if (action === "user.role_changed" || action === "agent_tool.updated") return "amber";
  if (action === "user.deactivated") return "rose";
  if (action === "auth.login" || action === "auth.logout") return "indigo";
  return "slate";
}

function safeDetailEntries(event: AdminAuditEvent) {
  if (!event.details) return [];

  const fields = event.action === "user.created"
    ? [["role", "Rôle attribué"]]
    : event.action === "user.role_changed"
      ? [["from_role", "Ancien rôle"], ["to_role", "Nouveau rôle"]]
      : [];

  return fields.flatMap(([key, label]) => {
    const value = event.details?.[key];
    if (!value || !Object.prototype.hasOwnProperty.call(roleLabels, value)) return [];
    return [{ label, value: roleLabels[value] }];
  });
}

export default function AdminActivityPage() {
  const { token, isLoading: authLoading } = useAuth();
  const [draft, setDraft] = useState<ActivityFilterDraft>({ ...emptyDraft });
  const [filters, setFilters] = useState<ActivityFilters>({});
  const [filterError, setFilterError] = useState("");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<AdminAuditEventsPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [selectedEvent, setSelectedEvent] = useState<AdminAuditEvent | null>(null);
  const requestIdRef = useRef(0);
  const closeDetailsButtonRef = useRef<HTMLButtonElement>(null);

  const loadEvents = useCallback(async () => {
    if (!token) return;
    const requestId = ++requestIdRef.current;
    setLoading(true);
    setLoadError("");
    try {
      const response = await listAdminAuditEvents(
        { ...filters, page, page_size: PAGE_SIZE },
        token,
      );
      if (requestId !== requestIdRef.current) return;
      if (response.total_pages === 0 && page !== 1) {
        setPage(1);
        return;
      }
      if (response.total_pages > 0 && page > response.total_pages) {
        setPage(response.total_pages);
        return;
      }
      setResult(response);
    } catch (error) {
      if (requestId === requestIdRef.current) {
        setLoadError(
          error instanceof Error
            ? error.message
            : "Impossible de charger le journal d’activité.",
        );
      }
    } finally {
      if (requestId === requestIdRef.current) setLoading(false);
    }
  }, [filters, page, token]);

  useEffect(() => {
    if (authLoading || !token) return;
    void Promise.resolve().then(loadEvents);
    return () => {
      requestIdRef.current += 1;
    };
  }, [authLoading, loadEvents, refreshVersion, token]);

  useEffect(() => {
    if (!selectedEvent) return;
    const focusTimer = window.setTimeout(
      () => closeDetailsButtonRef.current?.focus(),
      0,
    );
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSelectedEvent(null);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [selectedEvent]);

  const applyFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (draft.dateFrom && draft.dateTo && draft.dateFrom > draft.dateTo) {
      setFilterError("La date de début doit précéder ou correspondre à la date de fin.");
      return;
    }

    const nextFilters: ActivityFilters = {};
    if (draft.action) nextFilters.action = draft.action;
    if (draft.status === "success" || draft.status === "failure") {
      nextFilters.status = draft.status;
    }
    if (draft.dateFrom) nextFilters.date_from = toApiDate(draft.dateFrom);
    if (draft.dateTo) nextFilters.date_to = toApiDate(draft.dateTo, true);
    if (draft.actorEmail.trim()) nextFilters.actor_email = draft.actorEmail.trim();
    if (draft.targetEmail.trim()) nextFilters.target_email = draft.targetEmail.trim();

    setFilterError("");
    setPage(1);
    setFilters(nextFilters);
  };

  const resetFilters = () => {
    setDraft({ ...emptyDraft });
    setFilterError("");
    setPage(1);
    setFilters({});
  };

  const refresh = () => setRefreshVersion((current) => current + 1);
  const events = result?.items ?? [];
  const pageCount = Math.max(result?.total_pages ?? 0, 1);

  return (
    <div className="space-y-7">
      <AdminPageHeader
        title="Journal d’activité"
        description="Consultez les événements administratifs enregistrés par la plateforme."
        icon="activity"
        action={(
          <button
            type="button"
            onClick={refresh}
            disabled={loading || !token}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-wait disabled:opacity-60"
          >
            <span aria-hidden="true" className={loading ? "animate-spin" : ""}>↻</span>
            Actualiser
          </button>
        )}
      />

      {filterError && <AdminNotice tone="error">{filterError}</AdminNotice>}
      <AdminPanel
        title="Filtres"
        description="Affinez les événements par action, période ou adresse e-mail."
      >
        <form onSubmit={applyFilters}>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">Type d’action</span>
              <select
                value={draft.action}
                onChange={(event) => setDraft((current) => ({ ...current, action: event.target.value }))}
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              >
                <option value="">Toutes les actions</option>
                {actionOptions.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">Statut</span>
              <select
                value={draft.status}
                onChange={(event) => setDraft((current) => ({ ...current, status: event.target.value }))}
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              >
                <option value="">Tous les statuts</option>
                <option value="success">Réussie</option>
                <option value="failure">Échouée</option>
              </select>
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">Date de début</span>
              <input
                type="date"
                value={draft.dateFrom}
                onChange={(event) => setDraft((current) => ({ ...current, dateFrom: event.target.value }))}
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              />
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">Date de fin</span>
              <input
                type="date"
                value={draft.dateTo}
                onChange={(event) => setDraft((current) => ({ ...current, dateTo: event.target.value }))}
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              />
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">E-mail administrateur</span>
              <input
                type="email"
                value={draft.actorEmail}
                onChange={(event) => setDraft((current) => ({ ...current, actorEmail: event.target.value }))}
                placeholder="Adresse exacte"
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              />
            </label>

            <label className="block">
              <span className="mb-1.5 block text-xs font-medium text-slate-600">E-mail utilisateur concerné</span>
              <input
                type="email"
                value={draft.targetEmail}
                onChange={(event) => setDraft((current) => ({ ...current, targetEmail: event.target.value }))}
                placeholder="Adresse exacte"
                className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              />
            </label>
          </div>

          <div className="mt-4 flex flex-col gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end">
            <button
              type="button"
              onClick={resetFilters}
              className="min-h-10 rounded-xl px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
            >
              Réinitialiser
            </button>
            <button
              type="submit"
              className="min-h-10 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Appliquer les filtres
            </button>
          </div>
        </form>
      </AdminPanel>

      <AdminPanel
        title="Événements enregistrés"
        description={
          result
            ? `${result.total} événement${result.total === 1 ? "" : "s"} au total`
            : "Les événements chargés depuis le serveur apparaîtront ici."
        }
      >
        {loading ? (
          <div role="status" aria-label="Chargement du journal d’activité" className="space-y-3">
            {Array.from({ length: 5 }, (_, index) => (
              <AdminSkeleton key={index} className="h-16 w-full" />
            ))}
          </div>
        ) : loadError ? (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
            <p>{loadError}</p>
            <button type="button" onClick={refresh} className="mt-3 font-semibold underline underline-offset-2">
              Réessayer
            </button>
          </div>
        ) : events.length === 0 ? (
          <AdminEmptyState
            icon="activity"
            title={result?.total ? "Aucun événement sur cette page" : "Aucun événement à afficher"}
            description={
              result?.total
                ? "Utilisez la pagination ou modifiez les filtres."
                : "Aucun événement ne correspond aux filtres sélectionnés."
            }
          />
        ) : (
          <>
            <div className="space-y-3 xl:hidden">
              {events.map((event) => (
                <article key={event.id} className="rounded-xl border border-slate-200/80 bg-white p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-slate-500">{formatDate(event.created_at)}</p>
                      <p className="mt-1 break-all text-sm font-semibold text-slate-900">{event.actor_email}</p>
                    </div>
                    <AdminBadge tone={event.status === "success" ? "emerald" : "rose"}>
                      {event.status === "success" ? "Réussie" : "Échouée"}
                    </AdminBadge>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <AdminBadge tone={actionTone(event.action)}>{actionLabel(event.action)}</AdminBadge>
                    <span className="break-all text-xs text-slate-500">{event.target_email ?? "Aucun utilisateur concerné"}</span>
                  </div>
                  <p className="mt-3 text-sm leading-5 text-slate-600">{event.description}</p>
                  <button
                    type="button"
                    onClick={() => setSelectedEvent(event)}
                    className="mt-4 min-h-9 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:border-indigo-200 hover:bg-indigo-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
                  >
                    Consulter les détails
                  </button>
                </article>
              ))}
            </div>

            <div className="-mx-5 hidden overflow-x-auto sm:-mx-6 xl:block">
              <table className="w-full min-w-[1050px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-y border-slate-100 bg-slate-50/80 text-xs uppercase tracking-wide text-slate-500">
                    <th scope="col" className="px-6 py-3.5 font-semibold">Date et heure</th>
                    <th scope="col" className="px-4 py-3.5 font-semibold">Administrateur</th>
                    <th scope="col" className="px-4 py-3.5 font-semibold">Action</th>
                    <th scope="col" className="px-4 py-3.5 font-semibold">Utilisateur concerné</th>
                    <th scope="col" className="px-4 py-3.5 font-semibold">Description</th>
                    <th scope="col" className="px-4 py-3.5 font-semibold">Statut</th>
                    <th scope="col" className="px-6 py-3.5 text-right font-semibold">Détails</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {events.map((event) => (
                    <tr key={event.id} className="transition-colors hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-6 py-4 text-xs text-slate-600">
                        <time dateTime={event.created_at}>{formatDate(event.created_at)}</time>
                      </td>
                      <td className="max-w-48 break-all px-4 py-4 text-xs font-medium text-slate-700">{event.actor_email}</td>
                      <td className="px-4 py-4">
                        <AdminBadge tone={actionTone(event.action)}>{actionLabel(event.action)}</AdminBadge>
                      </td>
                      <td className="max-w-48 break-all px-4 py-4 text-xs text-slate-600">{event.target_email ?? "—"}</td>
                      <td className="max-w-72 px-4 py-4 text-sm leading-5 text-slate-600">{event.description}</td>
                      <td className="px-4 py-4">
                        <AdminBadge tone={event.status === "success" ? "emerald" : "rose"}>
                          {event.status === "success" ? "Réussie" : "Échouée"}
                        </AdminBadge>
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedEvent(event)}
                          className="rounded-lg px-2 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-50 hover:text-indigo-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
                        >
                          Consulter
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-5 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-slate-500">
                Page {result?.page ?? page} sur {pageCount}
                {result ? ` · ${result.total} résultat${result.total === 1 ? "" : "s"}` : ""}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={loading || page <= 1}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  className="min-h-10 rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Précédent
                </button>
                <button
                  type="button"
                  disabled={loading || page >= pageCount}
                  onClick={() => setPage((current) => current + 1)}
                  className="min-h-10 rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Suivant
                </button>
              </div>
            </div>
          </>
        )}
      </AdminPanel>

      {selectedEvent && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-slate-950/45 p-4 backdrop-blur-sm">
          <button
            type="button"
            aria-label="Fermer les détails de l’événement"
            onClick={() => setSelectedEvent(null)}
            className="absolute inset-0 h-full w-full cursor-default"
          />
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="audit-event-title"
            className="relative z-10 my-auto w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl shadow-slate-950/20 sm:p-7"
          >
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <span className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                  <WorkspaceIcon name="activity" className="h-5 w-5" />
                </span>
                <h2 id="audit-event-title" className="text-lg font-semibold tracking-tight text-slate-950">
                  Détails de l’événement
                </h2>
                <p className="mt-1 text-sm leading-5 text-slate-500">{formatDate(selectedEvent.created_at)}</p>
              </div>
              <button
                ref={closeDetailsButtonRef}
                type="button"
                onClick={() => setSelectedEvent(null)}
                aria-label="Fermer"
                className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
              >
                <WorkspaceIcon name="close" className="h-4 w-4" />
              </button>
            </div>

            <dl className="mt-6 grid gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2">
              <div>
                <dt className="text-xs font-medium text-slate-500">Administrateur</dt>
                <dd className="mt-1 break-all text-sm font-medium text-slate-800">{selectedEvent.actor_email}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Action</dt>
                <dd className="mt-1"><AdminBadge tone={actionTone(selectedEvent.action)}>{actionLabel(selectedEvent.action)}</AdminBadge></dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Utilisateur concerné</dt>
                <dd className="mt-1 break-all text-sm text-slate-800">{selectedEvent.target_email ?? "Aucun"}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Statut</dt>
                <dd className="mt-1">
                  <AdminBadge tone={selectedEvent.status === "success" ? "emerald" : "rose"}>
                    {selectedEvent.status === "success" ? "Réussie" : "Échouée"}
                  </AdminBadge>
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs font-medium text-slate-500">Description</dt>
                <dd className="mt-1 text-sm leading-6 text-slate-700">{selectedEvent.description}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-xs font-medium text-slate-500">Informations complémentaires</dt>
                {safeDetailEntries(selectedEvent).length > 0 ? (
                  <dd className="mt-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <dl className="space-y-2">
                      {safeDetailEntries(selectedEvent).map(({ label, value }) => (
                        <div key={label} className="flex flex-wrap justify-between gap-2 text-sm">
                          <dt className="text-slate-500">{label}</dt>
                          <dd className="font-medium text-slate-800">{value}</dd>
                        </div>
                      ))}
                    </dl>
                  </dd>
                ) : (
                  <dd className="mt-1 text-sm text-slate-500">Aucune information complémentaire.</dd>
                )}
              </div>
            </dl>
          </section>
        </div>
      )}
    </div>
  );
}
