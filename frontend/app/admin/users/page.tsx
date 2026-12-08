"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AdminRole,
  AdminUser,
  AdminUserCreate,
  createAdminUser,
  listAdminUsers,
  updateAdminUserRole,
  updateAdminUserStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import AdminToast from "@/components/admin/AdminToast";
import {
  AdminBadge,
  AdminEmptyState,
  AdminNotice,
  AdminPageHeader,
  AdminPanel,
  AdminSkeleton,
} from "@/components/admin/AdminUI";

const roleOptions: { value: AdminRole; label: string }[] = [
  { value: "candidate", label: "Candidat" },
  { value: "responsable_nau", label: "Responsable NAU" },
  { value: "admin", label: "Administrateur" },
];

const createRoleOptions: { value: AdminUserCreate["role"]; label: string }[] = [
  { value: "responsable_nau", label: "Responsable NAU" },
  { value: "admin", label: "Administrateur" },
];

function isAdminRole(role: string): role is AdminRole {
  return role === "candidate"
    || role === "responsable_nau"
    || role === "admin";
}

function roleLabel(role: string) {
  return roleOptions.find((option) => option.value === role)?.label ?? role;
}

export default function AdminUsersPage() {
  const { token } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [changingUserId, setChangingUserId] = useState<number | null>(null);
  const createUserButtonRef = useRef<HTMLButtonElement>(null);
  const createUserEmailRef = useRef<HTMLInputElement>(null);

  const loadUsers = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setLoadError("");
    try {
      setUsers(await listAdminUsers(token));
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Impossible de charger les utilisateurs.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void Promise.resolve().then(loadUsers);
  }, [loadUsers]);

  useEffect(() => {
    if (!showCreateForm) return;
    const createButton = createUserButtonRef.current;
    const focusTimer = window.setTimeout(() => createUserEmailRef.current?.focus(), 0);
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setShowCreateForm(false);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      window.removeEventListener("keydown", handleKeyDown);
      createButton?.focus();
    };
  }, [showCreateForm]);

  const visibleUsers = useMemo(() => {
    const query = search.trim().toLocaleLowerCase();
    return users.filter((user) => {
      const matchesSearch = !query
        || user.email.toLocaleLowerCase().includes(query)
        || (user.full_name ?? "").toLocaleLowerCase().includes(query);
      const matchesRole = roleFilter === "all" || user.role === roleFilter;
      const matchesStatus = statusFilter === "all"
        || (statusFilter === "active" ? user.is_active : !user.is_active);
      return matchesSearch && matchesRole && matchesStatus;
    });
  }, [roleFilter, search, statusFilter, users]);

  const createUser = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!token || saving) return;
    const form = event.currentTarget;
    const formData = new FormData(form);
    const email = String(formData.get("email") ?? "").trim();
    const fullName = String(formData.get("full_name") ?? "").trim();
    const password = String(formData.get("password") ?? "");
    const role = String(formData.get("role") ?? "");
    const emailInput = form.elements.namedItem("email");

    if (!email || !(emailInput instanceof HTMLInputElement) || !emailInput.checkValidity()) {
      setActionError("Saisissez une adresse courriel valide.");
      return;
    }
    if (!password) {
      setActionError("Le mot de passe temporaire est obligatoire.");
      return;
    }
    if (
      role !== "responsable_nau"
      && role !== "admin"
    ) {
      setActionError("Choisissez un rôle pris en charge pour la création d’un compte.");
      return;
    }

    setSaving(true);
    setActionError("");
    setNotice("");
    try {
      const created = await createAdminUser({
        email,
        password,
        full_name: fullName || null,
        role,
      }, token);
      setUsers((current) => [...current, created].sort((a, b) => a.id - b.id));
      setShowCreateForm(false);
      setNotice(`Le compte ${created.email} a été créé.`);
      form.reset();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Impossible de créer le compte.");
    } finally {
      setSaving(false);
    }
  };

  const changeRole = async (user: AdminUser, newRole: string) => {
    if (!token || changingUserId !== null || !isAdminRole(newRole)) return;
    if (newRole === user.role) return;
    const nextRoleLabel = roleLabel(newRole);
    if (!window.confirm(`Changer le rôle de ${user.email} pour « ${nextRoleLabel} » ?`)) return;

    setChangingUserId(user.id);
    setActionError("");
    setNotice("");
    try {
      const result = await updateAdminUserRole(user.id, newRole, token);
      setUsers((current) => current.map((item) => item.id === result.id
        ? { ...item, role: result.role }
        : item));
      setNotice(`Le rôle de ${user.email} est maintenant « ${nextRoleLabel} ».`);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Impossible de modifier le rôle.");
    } finally {
      setChangingUserId(null);
    }
  };

  const changeStatus = async (user: AdminUser) => {
    if (!token || changingUserId !== null) return;
    const nextStatus = !user.is_active;
    const action = nextStatus ? "activer" : "désactiver";
    if (!window.confirm(`Voulez-vous vraiment ${action} le compte ${user.email} ?`)) return;

    setChangingUserId(user.id);
    setActionError("");
    setNotice("");
    try {
      const result = await updateAdminUserStatus(user.id, nextStatus, token);
      setUsers((current) => current.map((item) => item.id === result.id
        ? { ...item, is_active: result.is_active }
        : item));
      setNotice(`Le compte ${user.email} est maintenant ${result.is_active ? "actif" : "inactif"}.`);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Impossible de modifier le statut du compte.");
    } finally {
      setChangingUserId(null);
    }
  };

  return (
    <div className="space-y-7">
      <AdminPageHeader
        title="Gestion des utilisateurs"
        description="Consultez les comptes et mettez à jour les rôles ou les accès disponibles."
        icon="users"
        action={(
          <button
            type="button"
            ref={createUserButtonRef}
            onClick={() => { setShowCreateForm(true); setActionError(""); }}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-indigo-600/15 transition hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
          >
            <span aria-hidden="true" className="text-lg leading-none">+</span>
            Ajouter un utilisateur
          </button>
        )}
      />

      {actionError && !showCreateForm && <AdminToast message={actionError} tone="error" onDismiss={() => setActionError("")} />}
      {notice && <AdminToast message={notice} tone="success" onDismiss={() => setNotice("")} />}

      <AdminPanel
        title="Répertoire des comptes"
        description={loading ? "Chargement des utilisateurs…" : `${users.length} compte${users.length === 1 ? "" : "s"} au total`}
      >
        <div className="mb-5 grid gap-3 md:grid-cols-[minmax(14rem,1fr)_12rem_12rem]">
          <label className="relative block">
            <span className="sr-only">Rechercher par nom ou adresse e-mail</span>
            <WorkspaceIcon name="users" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Nom ou adresse e-mail"
              className="min-h-11 w-full rounded-xl border border-slate-200 bg-white py-2.5 pl-10 pr-3 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            />
          </label>
          <label className="block">
            <span className="sr-only">Filtrer par rôle</span>
            <select
              value={roleFilter}
              onChange={(event) => setRoleFilter(event.target.value)}
              className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            >
              <option value="all">Tous les rôles</option>
              {roleOptions.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="sr-only">Filtrer par statut</span>
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            >
              <option value="all">Tous les statuts</option>
              <option value="active">Comptes actifs</option>
              <option value="inactive">Comptes inactifs</option>
            </select>
          </label>
        </div>

        {loading ? (
          <div className="space-y-3" role="status" aria-label="Chargement des utilisateurs">
            {Array.from({ length: 5 }, (_, index) => <AdminSkeleton key={index} className="h-14 w-full" />)}
          </div>
        ) : loadError ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800" role="alert">
            <p>{loadError}</p>
            <button type="button" onClick={() => void loadUsers()} className="mt-3 font-semibold underline underline-offset-2">Réessayer</button>
          </div>
        ) : users.length === 0 ? (
          <AdminEmptyState
            icon="users"
            title="Aucun utilisateur enregistré"
            description="Les comptes disponibles apparaîtront ici après leur création."
          />
        ) : visibleUsers.length === 0 ? (
          <AdminEmptyState
            icon="info"
            title="Aucun résultat"
            description="Aucun compte ne correspond à la recherche et aux filtres sélectionnés."
          />
        ) : (
          <>
            <div className="space-y-3 xl:hidden">
              {visibleUsers.map((user) => (
                <article key={user.id} className="rounded-xl border border-slate-200/80 bg-white p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-700">
                        {(user.full_name || user.email).slice(0, 1).toLocaleUpperCase()}
                      </span>
                      <span className="min-w-0">
                        <span className="block break-words text-sm font-semibold text-slate-900">{user.full_name || "Nom non renseigné"}</span>
                        <span className="mt-0.5 block break-all text-xs text-slate-500">{user.email}</span>
                      </span>
                    </div>
                    <AdminBadge tone={user.is_active ? "emerald" : "slate"}>
                      {user.is_active ? "Actif" : "Inactif"}
                    </AdminBadge>
                  </div>
                  <div className="mt-4 flex items-center justify-between gap-3">
                    <span className="text-xs font-medium text-slate-500">Rôle actuel</span>
                    <AdminBadge tone={user.role === "admin" ? "indigo" : user.role === "responsable_nau" ? "emerald" : "slate"}>
                      {roleLabel(user.role)}
                    </AdminBadge>
                  </div>
                  <label className="mt-4 block">
                    <span className="mb-1.5 block text-xs font-medium text-slate-600">Changer le rôle</span>
                    <select
                      id={`mobile-role-${user.id}`}
                      value={isAdminRole(user.role) ? user.role : ""}
                      disabled={changingUserId !== null || !isAdminRole(user.role)}
                      onChange={(event) => void changeRole(user, event.target.value)}
                      className="min-h-10 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
                    >
                      {!isAdminRole(user.role) && <option value="">Rôle non reconnu</option>}
                      {roleOptions.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                    </select>
                  </label>
                  <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                    <Link href={`/admin/users/${user.id}`} className="text-sm font-semibold text-indigo-700 hover:text-indigo-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600">
                      Consulter
                    </Link>
                    <button
                      type="button"
                      disabled={changingUserId !== null}
                      onClick={() => void changeStatus(user)}
                      className={`text-sm font-semibold disabled:cursor-wait disabled:opacity-50 ${user.is_active ? "text-rose-700" : "text-emerald-700"}`}
                    >
                      {changingUserId === user.id ? "Mise à jour…" : user.is_active ? "Désactiver" : "Activer"}
                    </button>
                  </div>
                </article>
              ))}
              <p className="px-1 pt-1 text-xs text-slate-500">{visibleUsers.length} résultat{visibleUsers.length === 1 ? "" : "s"}</p>
            </div>

          <div className="-mx-5 hidden overflow-x-auto sm:-mx-6 xl:block">
            <table className="w-full min-w-[900px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-y border-slate-100 bg-slate-50/80 text-xs uppercase tracking-wide text-slate-500">
                  <th scope="col" className="px-6 py-3.5 font-semibold">Utilisateur</th>
                  <th scope="col" className="px-4 py-3.5 font-semibold">Adresse e-mail</th>
                  <th scope="col" className="px-4 py-3.5 font-semibold">Rôle</th>
                  <th scope="col" className="px-4 py-3.5 font-semibold">Statut</th>
                  <th scope="col" className="px-6 py-3.5 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleUsers.map((user) => (
                  <tr key={user.id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-6 py-4">
                      <div className="flex min-w-0 items-center gap-3">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-700">
                          {(user.full_name || user.email).slice(0, 1).toLocaleUpperCase()}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-semibold text-slate-900">{user.full_name || "Nom non renseigné"}</span>
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <span className="block max-w-56 truncate text-sm text-slate-600">{user.email}</span>
                    </td>
                    <td className="px-4 py-4">
                      <AdminBadge tone={user.role === "admin" ? "indigo" : user.role === "responsable_nau" ? "emerald" : "slate"}>
                        {roleLabel(user.role)}
                      </AdminBadge>
                    </td>
                    <td className="px-4 py-4">
                      <AdminBadge tone={user.is_active ? "emerald" : "slate"}>
                        <span className={`mr-1.5 h-1.5 w-1.5 rounded-full ${user.is_active ? "bg-emerald-500" : "bg-slate-400"}`} />
                        {user.is_active ? "Actif" : "Inactif"}
                      </AdminBadge>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center justify-end gap-3">
                        <Link href={`/admin/users/${user.id}`} className="text-xs font-semibold text-indigo-700 hover:text-indigo-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600">
                          Consulter
                        </Link>
                        <label className="sr-only" htmlFor={`role-${user.id}`}>Changer le rôle de {user.email}</label>
                        <select
                          id={`role-${user.id}`}
                          value={isAdminRole(user.role) ? user.role : ""}
                          disabled={changingUserId !== null || !isAdminRole(user.role)}
                          onChange={(event) => void changeRole(user, event.target.value)}
                          className="max-w-40 rounded-lg border border-slate-200 bg-white px-2 py-2 text-xs text-slate-700 outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
                        >
                          {!isAdminRole(user.role) && <option value="">Rôle non reconnu</option>}
                          {roleOptions.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                        </select>
                        <button
                          type="button"
                          disabled={changingUserId !== null}
                          onClick={() => void changeStatus(user)}
                          className={`text-xs font-semibold underline-offset-2 hover:underline disabled:cursor-wait disabled:opacity-50 ${user.is_active ? "text-rose-700" : "text-emerald-700"}`}
                        >
                          {changingUserId === user.id ? "Mise à jour…" : user.is_active ? "Désactiver" : "Activer"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="px-6 pt-3 text-xs text-slate-500">{visibleUsers.length} résultat{visibleUsers.length === 1 ? "" : "s"}</p>
          </div>
          </>
        )}
      </AdminPanel>

      {showCreateForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/45 p-4 backdrop-blur-sm">
          <button
            type="button"
            aria-label="Fermer la fenêtre de création"
            onClick={() => setShowCreateForm(false)}
            className="absolute inset-0 h-full w-full cursor-default"
          />
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-user-title"
            className="relative z-10 my-auto w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl shadow-slate-950/20 sm:p-7"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <span className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                  <WorkspaceIcon name="users" className="h-5 w-5" />
                </span>
                <h2 id="create-user-title" className="text-lg font-semibold tracking-tight text-slate-950">Créer un utilisateur</h2>
                <p className="mt-1 text-sm leading-5 text-slate-500">La création est disponible pour les rôles pris en charge par l’API.</p>
              </div>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                aria-label="Fermer"
                className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
              >
                <WorkspaceIcon name="close" className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={createUser} className="mt-6 grid gap-4 sm:grid-cols-2">
              <label className="space-y-1.5 text-sm font-medium text-slate-700">
                <span>Adresse e-mail</span>
                <input ref={createUserEmailRef} name="email" type="email" autoComplete="email" required maxLength={254} className="min-h-11 w-full rounded-xl border border-slate-200 px-3 py-2.5 outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100" />
              </label>
              <label className="space-y-1.5 text-sm font-medium text-slate-700">
                <span>Nom complet <span className="font-normal text-slate-400">(facultatif)</span></span>
                <input name="full_name" type="text" autoComplete="name" className="min-h-11 w-full rounded-xl border border-slate-200 px-3 py-2.5 outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100" />
              </label>
              <label className="space-y-1.5 text-sm font-medium text-slate-700">
                <span>Mot de passe temporaire</span>
                <input name="password" type="password" autoComplete="new-password" required className="min-h-11 w-full rounded-xl border border-slate-200 px-3 py-2.5 outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100" />
              </label>
              <label className="space-y-1.5 text-sm font-medium text-slate-700">
                <span>Rôle initial</span>
                <select name="role" defaultValue="responsable_nau" required className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100">
                  {createRoleOptions.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                </select>
              </label>
              {actionError && <div className="sm:col-span-2"><AdminNotice tone="error">{actionError}</AdminNotice></div>}
              <div className="flex flex-col-reverse gap-3 pt-2 sm:col-span-2 sm:flex-row sm:justify-end">
                <button type="button" onClick={() => setShowCreateForm(false)} className="min-h-11 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50">
                  Annuler
                </button>
                <button type="submit" disabled={saving} className="min-h-11 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60">
                  {saving ? "Création en cours…" : "Créer le compte"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
