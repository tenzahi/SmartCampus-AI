"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AdminUser, listAdminUsers } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import {
  AdminEmptyState,
  AdminNotice,
  AdminPageHeader,
  AdminPanel,
  AdminSkeleton,
  AdminStatCard,
} from "@/components/admin/AdminUI";

export default function AdminDashboardPage() {
  const { token, user } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadUsers = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      setUsers(await listAdminUsers(token));
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Impossible de charger les utilisateurs.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void Promise.resolve().then(loadUsers);
  }, [loadUsers]);

  const total = users.length;
  const active = users.filter((item) => item.is_active).length;
  const inactive = total - active;
  const candidates = users.filter((item) => item.role === "candidate").length;
  const responsables = users.filter((item) => item.role === "responsable_nau").length;
  const admins = users.filter((item) => item.role === "admin").length;
  const firstName = user?.full_name?.trim().split(/\s+/)[0] || user?.email?.split("@")[0] || "Administrateur";

  const stats = [
    { label: "Utilisateurs", value: total, detail: "Comptes enregistrés", icon: "users" as const, tone: "indigo" as const },
    { label: "Comptes actifs", value: active, detail: "Accès actuellement activés", icon: "check" as const, tone: "emerald" as const },
    { label: "Comptes inactifs", value: inactive, detail: "Accès actuellement désactivés", icon: "info" as const, tone: "amber" as const },
    { label: "Candidats", value: candidates, detail: "Comptes candidats", icon: "profile" as const, tone: "slate" as const },
    { label: "Responsables NAU", value: responsables, detail: "Comptes Responsable NAU", icon: "school" as const, tone: "indigo" as const },
    { label: "Administrateurs", value: admins, detail: "Comptes administrateurs", icon: "shield" as const, tone: "rose" as const },
  ];

  return (
    <div className="space-y-7">
      <AdminPageHeader
        title="Tableau de bord"
        description={`Bonjour, ${firstName}. Voici l’essentiel sur les comptes de votre plateforme.`}
        action={(
          <Link href="/admin/users" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-indigo-600/15 transition hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600">
            <span aria-hidden="true">+</span>
            Gérer les utilisateurs
          </Link>
        )}
      />

      {error && (
        <AdminNotice tone="error">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p>{error}</p>
            <button type="button" onClick={() => void loadUsers()} className="w-fit font-semibold underline underline-offset-2">
              Réessayer
            </button>
          </div>
        </AdminNotice>
      )}

      <section aria-label="Statistiques des comptes" aria-busy={loading} className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4">
        {loading
          ? stats.map((stat) => <AdminSkeleton key={stat.label} className="h-28 rounded-2xl border border-slate-200/80 bg-white sm:h-32" />)
          : error
            ? <div className="col-span-full rounded-2xl border border-slate-200/80 bg-white"><AdminEmptyState icon="info" title="Indicateurs indisponibles" description="Les compteurs seront affichés dès que la liste des utilisateurs pourra être chargée." /></div>
            : stats.map((stat) => (
              <AdminStatCard key={stat.label} {...stat} />
            ))}
      </section>

      <AdminPanel title="Accès rapides" description="Les outils de gestion des comptes et de la plateforme.">
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { title: "Utilisateurs", description: "Gérer les comptes", href: "/admin/users", icon: "users" as const },
            { title: "Rôles", description: "Voir les responsabilités", href: "/admin/roles", icon: "shield" as const },
            { title: "Paramètres", description: "Informations de la plateforme", href: "/admin/settings", icon: "settings" as const },
          ].map((item) => (
            <Link key={item.href} href={item.href} className="group flex min-h-16 items-center gap-3 rounded-xl border border-slate-200 p-3 transition hover:border-indigo-200 hover:bg-indigo-50/50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 sm:p-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700 transition group-hover:bg-white">
                <WorkspaceIcon name={item.icon} className="h-4 w-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-slate-900">{item.title}</span>
                <span className="mt-0.5 block text-xs text-slate-500">{item.description}</span>
              </span>
              <span aria-hidden="true" className="text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-indigo-600">→</span>
            </Link>
          ))}
        </div>
      </AdminPanel>
    </div>
  );
}
