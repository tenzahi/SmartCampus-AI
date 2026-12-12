"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/AuthContext";
import EvaluatorPage from "@/components/EvaluatorPage";
import PageHeader from "@/components/PageHeader";

import { useRouter } from "next/navigation";

type Criteria = {
  id: number;
  name: string;
  description: string | null;
  max_score: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

type FormData = {
  name: string;
  description: string;
  max_score: number;
  is_active: boolean;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function CriteriaPage() {
  const { token, user, isLoading } = useAuth();
  const router = useRouter();

  const [criteria, setCriteria] = useState<Criteria[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editingCriteria, setEditingCriteria] = useState<Criteria | null>(null);
  const [formData, setFormData] = useState<FormData>({
    name: "",
    description: "",
    max_score: 10.0,
    is_active: true,
  });
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadCriteria = useCallback(async () => {
    if (!token) return;
    try {
      const response = await fetch(`${API_URL}/api/interview/criteria?active=false`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors du chargement");
      }
      const data = await response.json();
      setCriteria(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!isLoading && token) {
      // Chargement initial déclenché à la disponibilité de la session.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      void loadCriteria();
    }
  }, [isLoading, token, loadCriteria]);

  // Vérification du rôle
  if (isLoading) {
    return (
      <EvaluatorPage title="Critères d'évaluation" description="Chargement...">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      </EvaluatorPage>
    );
  }

  if (!token || user?.role !== "responsable_nau" && user?.role !== "admin") {
    return (
      <EvaluatorPage title="Accès refusé" description="Vous n'avez pas les droits nécessaires.">
        <div className="text-center py-12">
          <p className="text-rose-700">Seuls les responsables NAU et administrateurs peuvent accéder à cette page.</p>
          <button
            onClick={() => router.push("/candidate/dashboard")}
            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700"
          >
            Retour au tableau de bord
          </button>
        </div>
      </EvaluatorPage>
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError("");
    setSubmitting(true);

    try {
      const url = editingCriteria
        ? `${API_URL}/api/interview/criteria/${editingCriteria.id}`
        : `${API_URL}/api/interview/criteria`;
      const method = editingCriteria ? "PUT" : "POST";

      const response = await fetch(url, {
        method,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(formData),
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors de la sauvegarde");
      }

      setShowForm(false);
      setEditingCriteria(null);
      loadCriteria();
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = (c: Criteria) => {
    setEditingCriteria(c);
    setFormData({
      name: c.name,
      description: c.description || "",
      max_score: c.max_score,
      is_active: c.is_active,
    });
    setShowForm(true);
  };

  const handleNew = () => {
    setEditingCriteria(null);
    setFormData({
      name: "",
      description: "",
      max_score: 10.0,
      is_active: true,
    });
    setShowForm(true);
  };

  const handleCancel = () => {
    setShowForm(false);
    setEditingCriteria(null);
    setFormError("");
  };

  const handleToggleActive = async (c: Criteria) => {
    try {
      const response = await fetch(
        `${API_URL}/api/interview/criteria/${c.id}/toggle-active`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}` },
        }
      );
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors du changement d'état");
      }
      loadCriteria();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    }
  };

  const handleDelete = async (c: Criteria) => {
    if (!confirm(`Êtes-vous sûr de vouloir désactiver le critère "${c.name}" ?`)) {
      return;
    }
    try {
      const response = await fetch(
        `${API_URL}/api/interview/criteria/${c.id}`,
        {
          method: "DELETE",
          headers: { Authorization: `Bearer ${token}` },
        }
      );
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors de la suppression");
      }
      loadCriteria();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    }
  };

  return (
    <EvaluatorPage title="Gestion des critères d'évaluation" description="Créer, modifier et gérer les critères pour l'évaluation des candidats">
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <PageHeader variant="candidate" title="Critères d'évaluation" description="Définissez les critères de notation pour les entretiens" />
          <button
            onClick={handleNew}
            className="candidate-primary-button rounded-xl px-4 py-2.5 text-sm font-semibold"
          >
            Nouveau critère
          </button>
        </div>

        {error && (
          <div className="bg-rose-50 text-rose-700 p-4 rounded-xl border border-rose-100 flex items-center gap-3">
            <span className="text-sm font-medium">{error}</span>
            <button
              onClick={() => setError("")}
              className="ml-auto text-rose-500 hover:text-rose-700"
            >
              ×
            </button>
          </div>
        )}

        {showForm && (
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-slate-900 mb-4">
              {editingCriteria ? "Modifier le critère" : "Nouveau critère"}
            </h3>
            <form onSubmit={handleSubmit} className="space-y-4">
              {formError && (
                <div className="bg-rose-50 text-rose-700 p-3 rounded-xl border border-rose-100 text-sm font-medium">
                  {formError}
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                  Nom du critère <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  required
                  className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                  placeholder="ex: Connaissances techniques, Communication"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                  Description
                </label>
                <textarea
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  rows={3}
                  className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                  placeholder="Description optionnelle du critère..."
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                    Score maximum <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="number"
                    min="0.1"
                    max="100"
                    step="0.1"
                    value={formData.max_score}
                    onChange={(e) => setFormData({ ...formData, max_score: parseFloat(e.target.value) || 10.0 })}
                    required
                    className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                  />
                </div>

                <div className="flex items-end">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.is_active}
                      onChange={(e) => setFormData({ ...formData, is_active: e.target.checked })}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span className="text-sm font-medium text-slate-700">Critère actif</span>
                  </label>
                </div>
              </div>

              <div className="flex gap-3 pt-4">
                <button
                  type="submit"
                  disabled={submitting}
                  className="candidate-primary-button rounded-xl px-5 py-2.5 text-sm font-semibold"
                >
                  {submitting ? "Sauvegarde..." : editingCriteria ? "Mettre à jour" : "Créer"}
                </button>
                <button
                  type="button"
                  onClick={handleCancel}
                  className="candidate-secondary-button rounded-xl px-5 py-2.5 text-sm font-semibold"
                >
                  Annuler
                </button>
              </div>
            </form>
          </div>
        )}

        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          {loading ? (
            <div className="p-8 text-center">
              <div className="mx-auto h-8 w-8 animate-spin rounded-full border-b-2 border-sky-500" />
              <p className="mt-4 text-sm text-slate-500">Chargement des critères...</p>
            </div>
          ) : criteria.length === 0 ? (
            <div className="p-10 text-center">
              <p className="text-slate-500">Aucun critère pour le moment.</p>
              <button
                onClick={handleNew}
                className="mt-4 inline-flex text-sm font-semibold text-blue-700 hover:text-indigo-700"
              >
                Créer le premier critère →
              </button>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {criteria.map((c) => (
                <li
                  key={c.id}
                  className="flex flex-col gap-4 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 items-start gap-4">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
                      <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-5 h-5">
                        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.177-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z" />
                      </svg>
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {c.name}
                      </p>
                      <div className="mt-1 flex flex-wrap gap-2 text-xs text-slate-500">
                        {c.description && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                            {c.description.substring(0, 50)}{c.description.length > 50 ? "..." : ""}
                          </span>
                        )}
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                          Max: {c.max_score}
                        </span>
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full ${
                          c.is_active
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-rose-100 text-rose-700"
                        }`}>
                          {c.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-wrap gap-2">
                    <button
                      onClick={() => handleEdit(c)}
                      className="candidate-secondary-button rounded-xl px-3 py-1.5 text-xs font-semibold"
                    >
                      Modifier
                    </button>
                    <button
                      onClick={() => handleToggleActive(c)}
                      className={`rounded-xl px-3 py-1.5 text-xs font-semibold ${
                        c.is_active
                          ? "bg-amber-100 text-amber-700 hover:bg-amber-200"
                          : "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"
                      }`}
                    >
                      {c.is_active ? "Désactiver" : "Activer"}
                    </button>
                    {user?.role === "admin" && (
                      <button
                        onClick={() => handleDelete(c)}
                        className="bg-rose-100 text-rose-700 hover:bg-rose-200 rounded-xl px-3 py-1.5 text-xs font-semibold"
                      >
                        Supprimer
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </EvaluatorPage>
  );
}
