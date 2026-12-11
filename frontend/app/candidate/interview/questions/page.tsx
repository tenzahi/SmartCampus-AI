"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/AuthContext";
import EvaluatorPage from "@/components/EvaluatorPage";
import PageHeader from "@/components/PageHeader";
import { useRouter } from "next/navigation";

type Question = {
  id: number;
  text: string;
  category: string | null;
  type: string | null;
  score_weight: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

type FormData = {
  text: string;
  category: string;
  type: string;
  score_weight: number;
  is_active: boolean;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function QuestionsPage() {
  const { token, user, isLoading } = useAuth();
  const router = useRouter();

  const [questions, setQuestions] = useState<Question[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);
  const [formData, setFormData] = useState<FormData>({
    text: "",
    category: "",
    type: "",
    score_weight: 1.0,
    is_active: true,
  });
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadQuestions = useCallback(async () => {
    if (!token) return;
    try {
      const response = await fetch(`${API_URL}/api/interview/questions?active=false`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const err = await response.json();
        const errorMessage = err.error || err.detail || "Erreur lors du chargement";
        throw new Error(errorMessage);
      }
      const data = await response.json();
      setQuestions(data);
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
      void loadQuestions();
    }
  }, [isLoading, token, loadQuestions]);

  // Vérification du rôle
  if (isLoading) {
    return (
      <EvaluatorPage title="Questions d'entretien" description="Chargement...">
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
      const url = editingQuestion
        ? `${API_URL}/api/interview/questions/${editingQuestion.id}`
        : `${API_URL}/api/interview/questions`;
      const method = editingQuestion ? "PUT" : "POST";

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
      setEditingQuestion(null);
      loadQuestions();
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = (question: Question) => {
    setEditingQuestion(question);
    setFormData({
      text: question.text,
      category: question.category || "",
      type: question.type || "",
      score_weight: question.score_weight,
      is_active: question.is_active,
    });
    setShowForm(true);
  };

  const handleNew = () => {
    setEditingQuestion(null);
    setFormData({
      text: "",
      category: "",
      type: "",
      score_weight: 1.0,
      is_active: true,
    });
    setShowForm(true);
  };

  const handleCancel = () => {
    setShowForm(false);
    setEditingQuestion(null);
    setFormError("");
  };

  const handleToggleActive = async (question: Question) => {
    try {
      const response = await fetch(
        `${API_URL}/api/interview/questions/${question.id}/toggle-active`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}` },
        }
      );
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors du changement d'état");
      }
      loadQuestions();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    }
  };

  const handleDelete = async (question: Question) => {
    if (!confirm(`Êtes-vous sûr de vouloir désactiver la question "${question.text.substring(0, 50)}..." ?`)) {
      return;
    }
    try {
      const response = await fetch(
        `${API_URL}/api/interview/questions/${question.id}`,
        {
          method: "DELETE",
          headers: { Authorization: `Bearer ${token}` },
        }
      );
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors de la suppression");
      }
      loadQuestions();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    }
  };

  return (
    <EvaluatorPage title="Gestion des questions d'entretien" description="Créer, modifier et gérer les questions de la banque de questions">
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <PageHeader variant="candidate" title="Banque de questions" description="Gérez les questions d'entretien pour l'évaluation des candidats" />
          <button
            onClick={handleNew}
            className="candidate-primary-button rounded-xl px-4 py-2.5 text-sm font-semibold"
          >
            Nouvelle question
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
              {editingQuestion ? "Modifier la question" : "Nouvelle question"}
            </h3>
            <form onSubmit={handleSubmit} className="space-y-4">
              {formError && (
                <div className="bg-rose-50 text-rose-700 p-3 rounded-xl border border-rose-100 text-sm font-medium">
                  {formError}
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                  Texte de la question <span className="text-rose-500">*</span>
                </label>
                <textarea
                  value={formData.text}
                  onChange={(e) => setFormData({ ...formData, text: e.target.value })}
                  required
                  rows={4}
                  className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                  placeholder="Entrez le texte de la question..."
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                    Catégorie
                  </label>
                  <input
                    type="text"
                    value={formData.category}
                    onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                    placeholder="ex: technique, comportementale"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                    Type
                  </label>
                  <input
                    type="text"
                    value={formData.type}
                    onChange={(e) => setFormData({ ...formData, type: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                    placeholder="ex: théorique, pratique"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-2 uppercase tracking-wider">
                    Poids de la note
                  </label>
                  <input
                    type="number"
                    min="0.1"
                    max="10"
                    step="0.1"
                    value={formData.score_weight}
                    onChange={(e) => setFormData({ ...formData, score_weight: parseFloat(e.target.value) || 1.0 })}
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
                    <span className="text-sm font-medium text-slate-700">Question active</span>
                  </label>
                </div>
              </div>

              <div className="flex gap-3 pt-4">
                <button
                  type="submit"
                  disabled={submitting}
                  className="candidate-primary-button rounded-xl px-5 py-2.5 text-sm font-semibold"
                >
                  {submitting ? "Sauvegarde..." : editingQuestion ? "Mettre à jour" : "Créer"}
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
              <p className="mt-4 text-sm text-slate-500">Chargement des questions...</p>
            </div>
          ) : questions.length === 0 ? (
            <div className="p-10 text-center">
              <p className="text-slate-500">Aucune question pour le moment.</p>
              <button
                onClick={handleNew}
                className="mt-4 inline-flex text-sm font-semibold text-blue-700 hover:text-indigo-700"
              >
                Créer la première question →
              </button>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {questions.map((question) => (
                <li
                  key={question.id}
                  className="flex flex-col gap-4 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 items-start gap-4">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
                      <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-5 h-5">
                        <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5m-6-15l7.5 7.5-7.5 7.5m6-15l7.5 7.5-7.5 7.5m-6-15l7.5 7.5-7.5 7.5" />
                      </svg>
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {question.text}
                      </p>
                      <div className="mt-1 flex flex-wrap gap-2 text-xs text-slate-500">
                        {question.category && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                            {question.category}
                          </span>
                        )}
                        {question.type && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                            {question.type}
                          </span>
                        )}
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                          Poids: {question.score_weight}
                        </span>
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full ${
                          question.is_active
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-rose-100 text-rose-700"
                        }`}>
                          {question.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-wrap gap-2">
                    <button
                      onClick={() => handleEdit(question)}
                      className="candidate-secondary-button rounded-xl px-3 py-1.5 text-xs font-semibold"
                    >
                      Modifier
                    </button>
                    <button
                      onClick={() => handleToggleActive(question)}
                      className={`rounded-xl px-3 py-1.5 text-xs font-semibold ${
                        question.is_active
                          ? "bg-amber-100 text-amber-700 hover:bg-amber-200"
                          : "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"
                      }`}
                    >
                      {question.is_active ? "Désactiver" : "Activer"}
                    </button>
                    {user?.role === "admin" && (
                      <button
                        onClick={() => handleDelete(question)}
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
