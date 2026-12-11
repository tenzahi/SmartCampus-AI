"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AdminRole, AdminUser, listAdminUsers, updateAdminUserRole } from "@/lib/api";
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

const assignableRoles: { value: AdminRole; label: string }[] = [
  { value: "candidate", label: "Candidat" },
  { value: "responsable_nau", label: "Responsable NAU" },
  { value: "admin", label: "Administrateur" },
];

type RoleTheme =
  | "candidate"
  | "responsableNau"
  | "admin"
  | "responsableIit"
  | "responsableIsb"
  | "responsableInterview"
  | "direction";

const roleThemes: Record<
  RoleTheme,
  { iconBackground: string; iconColor: string; marker: string; hoverBorder: string }
> = {
  candidate: {
    iconBackground: "bg-[#EFF6FF]",
    iconColor: "text-[#2563EB]",
    marker: "bg-[#2563EB]",
    hoverBorder: "hover:border-blue-200",
  },
  responsableNau: {
    iconBackground: "bg-[#ECFDF5]",
    iconColor: "text-[#059669]",
    marker: "bg-[#059669]",
    hoverBorder: "hover:border-emerald-200",
  },
  admin: {
    iconBackground: "bg-[#F5F3FF]",
    iconColor: "text-[#7C3AED]",
    marker: "bg-[#7C3AED]",
    hoverBorder: "hover:border-violet-200",
  },
  responsableIit: {
    iconBackground: "bg-[#EEF2FF]",
    iconColor: "text-[#4F46E5]",
    marker: "bg-[#4F46E5]",
    hoverBorder: "hover:border-indigo-200",
  },
  responsableIsb: {
    iconBackground: "bg-[#FFFBEB]",
    iconColor: "text-[#D97706]",
    marker: "bg-[#D97706]",
    hoverBorder: "hover:border-amber-200",
  },
  responsableInterview: {
    iconBackground: "bg-[#FFF1F2]",
    iconColor: "text-[#E11D48]",
    marker: "bg-[#E11D48]",
    hoverBorder: "hover:border-rose-200",
  },
  direction: {
    iconBackground: "bg-[#ECFEFF]",
    iconColor: "text-[#0891B2]",
    marker: "bg-[#0891B2]",
    hoverBorder: "hover:border-cyan-200",
  },
};

const roles: {
  value: AdminRole | null;
  label: string;
  description: string;
  responsibilities: string[];
  icon: "profile" | "school" | "shield" | "layers" | "book" | "video" | "chart";
  theme: RoleTheme;
}[] = [
  {
    value: "candidate",
    label: "Candidat",
    description: "Un espace pour préparer et suivre son parcours d’orientation.",
    responsibilities: ["Consulter les formations et les recommandations", "Utiliser l’assistant et suivre ses démarches"],
    icon: "profile",
    theme: "candidate",
  },
  {
    value: "responsable_nau",
    label: "Responsable NAU",
    description: "Un espace de suivi des dossiers et du catalogue académique.",
    responsibilities: ["Consulter les dossiers candidats", "Gérer les formations, spécialités, programmes et informations associées"],
    icon: "school",
    theme: "responsableNau",
  },
  {
    value: "admin",
    label: "Administrateur",
    description: "Un espace de supervision et de gestion de la plateforme.",
    responsibilities: ["Gérer les comptes et leurs accès", "Consulter les informations de la plateforme"],
    icon: "shield",
    theme: "admin",
  },
  {
    value: null,
    label: "Responsable IIT",
    description: "Rôle métier associé à l’IIT.",
    responsibilities: ["Responsabilités détaillées à confirmer dans le référentiel SA-5."],
    icon: "layers",
    theme: "responsableIit",
  },
  {
    value: null,
    label: "Responsable ISB",
    description: "Rôle métier associé à l’ISB.",
    responsibilities: ["Responsabilités détaillées à confirmer dans le référentiel SA-5."],
    icon: "book",
    theme: "responsableIsb",
  },
  {
    value: null,
    label: "Direction",
    description: "Rôle métier associé au pilotage de l’établissement.",
    responsibilities: ["Responsabilités détaillées à confirmer dans le référentiel SA-5."],
    icon: "chart",
    theme: "direction",
  },
];

export default function AdminRolesPage() {
  const { token } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [changingRoleId, setChangingRoleId] = useState<number | null>(null);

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

  const visibleUsers = useMemo(() => {
    const query = search.trim().toLocaleLowerCase();
    return users.filter((user) => {
      const matchesSearch = !query
        || user.email.toLocaleLowerCase().includes(query)
        || (user.full_name ?? "").toLocaleLowerCase().includes(query);
      return matchesSearch && (roleFilter === "all" || user.role === roleFilter);
    });
  }, [roleFilter, search, users]);

  const updateRole = async (user: AdminUser, value: string, select: HTMLSelectElement) => {
    const selectedRole = assignableRoles.find((role) => role.value === value);
    if (!token || changingRoleId !== null || !selectedRole || value === user.role) return;
    if (!window.confirm(`Changer le rôle de ${user.email} pour « ${selectedRole.label} » ?`)) {
      select.value = user.role;
      return;
    }

    setChangingRoleId(user.id);
    setActionError("");
    setNotice("");
    try {
      const result = await updateAdminUserRole(user.id, selectedRole.value, token);
      setUsers((current) => current.map((item) => item.id === result.id
        ? { ...item, role: result.role }
        : item));
      setNotice(`Le rôle de ${user.email} est maintenant « ${selectedRole.label} ».`);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Impossible de modifier le rôle.");
      select.value = user.role;
    } finally {
      setChangingRoleId(null);
    }
  };

  return (
    <div className="space-y-7">
      <AdminPageHeader
        title="Rôles et responsabilités"
        description="Consultez les différents rôles de la plateforme et les responsabilités associées."
        icon="shield"
      />

      {actionError && <AdminToast message={actionError} tone="error" onDismiss={() => setActionError("")} />}
      {notice && <AdminToast message={notice} tone="success" onDismiss={() => setNotice("")} />}

      <AdminNotice tone="info">
        Les rôles Candidat, Responsable NAU et Administrateur peuvent être attribués depuis cette page. Les autres rôles présentent des responsabilités métier et ne sont pas modifiables ici.
      </AdminNotice>

      <section
        aria-label="Rôles et responsabilités"
        className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3"
      >
        {roles.map((role) => {
          const count = role.value ? users.filter((user) => user.role === role.value).length : null;
          const theme = roleThemes[role.theme];

          return (
            <article
              key={role.label}
              className={`group flex flex-col rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] transition-all duration-200 ease-out hover:-translate-y-1 hover:shadow-[0_12px_28px_rgba(15,23,42,0.08)] sm:p-6 ${theme.hoverBorder}`}
            >
              <div className="flex items-start justify-between gap-3">
                <span
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${theme.iconBackground} ${theme.iconColor}`}
                >
                  <WorkspaceIcon name={role.icon} className="h-6 w-6" />
                </span>
                <AdminBadge tone={role.value ? "indigo" : "slate"}>
                  {role.value
                    ? loading ? "…" : loadError ? "Comptes indisponibles" : `${count} compte${count === 1 ? "" : "s"}`
                    : "Responsabilité métier"}
                </AdminBadge>
              </div>
              <h2 className="mt-5 text-lg font-semibold tracking-tight text-slate-900">
                {role.label}
              </h2>
              <p className="mt-2 text-sm leading-6 text-slate-500">{role.description}</p>
              <ul className="mt-5 space-y-3 border-t border-slate-100 pt-4">
                {role.responsibilities.map((responsibility) => (
                  <li
                    key={responsibility}
                    className="flex gap-3 text-sm leading-6 text-slate-600"
                  >
                    <span
                      aria-hidden="true"
                      className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${theme.marker}`}
                    />
                    <span>{responsibility}</span>
                  </li>
                ))}
              </ul>
            </article>
          );
        })}
      </section>

      <AdminPanel
        title="Attributions des comptes"
        description="Consultez les comptes et changez leur rôle lorsque celui-ci est disponible."
      >
        <div className="mb-5 grid gap-3 sm:grid-cols-2">
          <label>
            <span className="sr-only">Rechercher un compte</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Rechercher par nom ou e-mail"
              className="min-h-11 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            />
          </label>
          <label>
            <span className="sr-only">Filtrer les comptes par rôle</span>
            <select
              value={roleFilter}
              onChange={(event) => setRoleFilter(event.target.value)}
              className="min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            >
              <option value="all">Tous les rôles</option>
              {assignableRoles.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
            </select>
          </label>
        </div>

        {loading ? (
          <div className="space-y-3" role="status" aria-label="Chargement des rôles">
            {Array.from({ length: 4 }, (_, index) => <AdminSkeleton key={index} className="h-14 w-full" />)}
          </div>
        ) : loadError ? (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
            <p>{loadError}</p>
            <button type="button" onClick={() => void loadUsers()} className="mt-3 font-semibold underline underline-offset-2">Réessayer</button>
          </div>
        ) : users.length === 0 ? (
          <AdminEmptyState icon="users" title="Aucun compte disponible" description="Les attributions apparaîtront ici lorsque des comptes seront enregistrés." />
        ) : visibleUsers.length === 0 ? (
          <AdminEmptyState icon="info" title="Aucun résultat" description="Aucun compte ne correspond à la recherche et au rôle choisis." />
        ) : (
          <>
          <div className="space-y-3 xl:hidden">
            {visibleUsers.map((user) => (
              <article key={user.id} className="rounded-xl border border-slate-200/80 bg-white p-4">
                <p className="font-semibold text-slate-900">{user.full_name || "Nom non renseigné"}</p>
                <p className="mt-0.5 break-all text-xs text-slate-500">{user.email}</p>
                <div className="mt-3">
                  <AdminBadge tone={user.role === "admin" ? "indigo" : user.role === "candidate" ? "slate" : "emerald"}>
                    {assignableRoles.find((role) => role.value === user.role)?.label ?? user.role}
                  </AdminBadge>
                </div>
                <label className="mt-4 block">
                  <span className="mb-1.5 block text-xs font-medium text-slate-600">Changer le rôle</span>
                  <select
                    id={`mobile-role-${user.id}`}
                    value={assignableRoles.some((role) => role.value === user.role) ? user.role : ""}
                    disabled={changingRoleId !== null || !assignableRoles.some((role) => role.value === user.role)}
                    onChange={(event) => void updateRole(user, event.target.value, event.currentTarget)}
                    className="min-h-10 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
                  >
                    {!assignableRoles.some((role) => role.value === user.role) && <option value="">Rôle non reconnu</option>}
                    {assignableRoles.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                  </select>
                </label>
                {changingRoleId === user.id && <p className="mt-2 text-xs text-slate-500">Enregistrement…</p>}
              </article>
            ))}
            <p className="px-1 pt-1 text-xs text-slate-500">{visibleUsers.length} compte{visibleUsers.length === 1 ? "" : "s"}</p>
          </div>

          <div className="-mx-5 hidden overflow-x-auto sm:-mx-6 xl:block">
            <table className="w-full min-w-[640px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-y border-slate-100 bg-slate-50/80 text-xs uppercase tracking-wide text-slate-500">
                  <th scope="col" className="px-6 py-3.5 font-semibold">Utilisateur</th>
                  <th scope="col" className="px-4 py-3.5 font-semibold">Rôle actuel</th>
                  <th scope="col" className="px-6 py-3.5 font-semibold">Changer le rôle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleUsers.map((user) => (
                  <tr key={user.id} className="hover:bg-slate-50/70">
                    <td className="px-6 py-4">
                      <p className="font-semibold text-slate-900">{user.full_name || "Nom non renseigné"}</p>
                      <p className="mt-0.5 text-xs text-slate-500">{user.email}</p>
                    </td>
                    <td className="px-4 py-4">
                      <AdminBadge tone={user.role === "admin" ? "indigo" : user.role === "candidate" ? "slate" : "emerald"}>
                        {assignableRoles.find((role) => role.value === user.role)?.label ?? user.role}
                      </AdminBadge>
                    </td>
                    <td className="px-6 py-4">
                      <label className="sr-only" htmlFor={`role-${user.id}`}>Nouveau rôle pour {user.email}</label>
                      <select
                        id={`role-${user.id}`}
                        value={assignableRoles.some((role) => role.value === user.role) ? user.role : ""}
                        disabled={changingRoleId !== null || !assignableRoles.some((role) => role.value === user.role)}
                        onChange={(event) => void updateRole(user, event.target.value, event.currentTarget)}
                        className="min-w-48 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
                      >
                        {!assignableRoles.some((role) => role.value === user.role) && <option value="">Rôle non reconnu</option>}
                        {assignableRoles.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                      </select>
                      {changingRoleId === user.id && <span className="ml-2 text-xs text-slate-500">Enregistrement…</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="px-6 pt-3 text-xs text-slate-500">{visibleUsers.length} compte{visibleUsers.length === 1 ? "" : "s"}</p>
          </div>
          </>
        )}
      </AdminPanel>
    </div>
  );
}
