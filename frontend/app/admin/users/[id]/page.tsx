"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import { useCallback, useEffect, useState } from "react";
import { AdminUser, listAdminUsers } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import PageHeader from "@/components/PageHeader";

function roleLabel(role: string) {
  if (role === "admin") return "Administrateur";
  if (role === "responsable_nau") return "Responsable NAU";
  if (role === "candidate") return "Candidat";
  return role;
}

export default function AdminUserDetailPage() {
  return (
    <Suspense fallback={<p role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-slate-600 shadow-sm">Chargement du compte…</p>}>
      <AdminUserDetailContent />
    </Suspense>
  );
}

function AdminUserDetailContent() {
  const { id } = useParams<{ id: string }>();
  const { token } = useAuth();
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

  const numericId = /^\d+$/.test(id) ? Number(id) : NaN;
  const user = users.find((item) => item.id === numericId);

  return (
    <div className="space-y-6">
      <div>
        <Link href="/admin/users" className="text-sm font-semibold text-sky-800 hover:underline">← Retour aux utilisateurs</Link>
        <div className="mt-5">
          <PageHeader eyebrow="Administration" title="Détail du compte" />
        </div>
      </div>

      {loading ? (
        <p role="status" className="rounded-2xl border border-slate-200 bg-white p-8 text-slate-600 shadow-sm">Chargement du compte…</p>
      ) : error ? (
        <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
          <p>{error}</p>
          <button type="button" onClick={() => void loadUsers()} className="mt-3 font-semibold underline underline-offset-2">Réessayer</button>
        </div>
      ) : !user ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <h2 className="font-semibold text-slate-900">Compte introuvable</h2>
          <p className="mt-2 text-sm text-slate-600">Ce compte n’apparaît pas dans la liste des utilisateurs accessible à l’administrateur.</p>
        </div>
      ) : (
        <section className="max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <h2 className="text-lg font-semibold text-slate-900">{user.full_name || user.email}</h2>
          <dl className="mt-6 grid gap-5 sm:grid-cols-2">
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Identifiant</dt>
              <dd className="mt-1 break-all text-slate-900">{user.id}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Nom complet</dt>
              <dd className="mt-1 break-words text-slate-900">{user.full_name || "Non renseigné"}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Adresse courriel</dt>
              <dd className="mt-1 break-all text-slate-900">{user.email}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Rôle</dt>
              <dd className="mt-1 text-slate-900">{roleLabel(user.role)}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Statut</dt>
              <dd className="mt-1 text-slate-900">{user.is_active ? "Actif" : "Inactif"}</dd>
            </div>
          </dl>
          <p className="mt-6 border-t border-slate-100 pt-4 text-sm text-slate-500">Les informations affichées sont celles fournies par la liste des utilisateurs. Aucun détail ou secret d’authentification n’est exposé.</p>
        </section>
      )}
    </div>
  );
}
