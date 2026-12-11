"use client";

import { useState, useCallback, Suspense } from "react";
import { useAuth } from "@/lib/AuthContext";
import EvaluatorPage from "@/components/EvaluatorPage";
import { useRouter, useParams } from "next/navigation";
import { useEvaluationWorkspace, useCreateEvaluation } from "@/lib/interviewEvaluation";

export default function EvaluationPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50">
          <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-sky-500" />
        </div>
      }
    >
      <EvaluationPageContent />
    </Suspense>
  );
}

function EvaluationPageContent() {
  const router = useRouter();
  const params = useParams();
  const sessionId = Number(params.sessionId);
  const { token } = useAuth();

  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [localScores, setLocalScores] = useState<Record<number, number>>({});
  const [localComments, setLocalComments] = useState<Record<number, string>>({});
  const [strengths, setStrengths] = useState("");
  const [areasForImprovement, setAreasForImprovement] = useState("");
  const [generalComments, setGeneralComments] = useState("");

  const { data: workspace, isLoading: workspaceLoading, error: workspaceError } = useEvaluationWorkspace(sessionId, token);
  const createMutation = useCreateEvaluation();

  const handleBack = useCallback(() => {
    router.push("/responsable/evaluations");
  }, [router]);

  const handleSubmit = useCallback(
    async (payload: CreateEvaluationPayload) => {
      if (!workspace?.session_id) return;
      setSubmitting(true);
      setError("");
      try {
        const created = await createMutation.mutateAsync({
          sessionId: workspace.session_id,
          payload,
          token: token || "",
        });
        router.push(
          created.report_id
            ? `/responsable/reports/${created.report_id}`
            : "/responsable/evaluations",
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erreur lors de la sauvegarde");
      } finally {
        setSubmitting(false);
      }
    },
    [workspace, token, createMutation, router]
  );

  const handleScoreChange = useCallback((criterionId: number, value: string) => {
    if (value === "" || !isNaN(parseFloat(value))) {
      setLocalScores(prev => ({ ...prev, [criterionId]: parseFloat(value) || 0 }));
    }
  }, []);

  const handleCommentChange = useCallback((criterionId: number, value: string) => {
    setLocalComments(prev => ({ ...prev, [criterionId]: value }));
  }, []);

  // Handle loading and error states
  if (workspaceLoading) {
    return (
      <EvaluatorPage title="Chargement..." description="Chargement de l'entretien...">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      </EvaluatorPage>
    );
  }

  // Handle error from workspace query
  if (workspaceError) {
    return (
      <EvaluatorPage title="Erreur" description="Erreur lors du chargement de l'entretien">
        <div className="mb-6 rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm font-medium text-rose-700">
          {workspaceError.message || "Erreur lors du chargement de l'entretien"}
        </div>
        <button
          onClick={handleBack}
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700"
        >
          Retour à la liste
        </button>
      </EvaluatorPage>
    );
  }

  if (!workspace) {
    return (
      <EvaluatorPage title="Entretien introuvable" description="L'entretien demandé n&apos;existe pas ou n&apos;est pas accessible.">
        <button
          onClick={handleBack}
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700"
        >
          Retour à la liste
        </button>
      </EvaluatorPage>
    );
  }

  if (workspace.already_evaluated) {
    return (
      <EvaluatorPage title="Déjà évalué" description="Cet entretien a déjà été évalué.">
        <button
          onClick={() =>
            router.push(
              workspace.report_id
                ? `/responsable/reports/${workspace.report_id}`
                : "/responsable/evaluations",
            )
          }
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700"
        >
          Voir le rapport existant
        </button>
      </EvaluatorPage>
    );
  }

  const criteria = workspace.criteria || [];

  return (
    <EvaluatorPage
      title={`Évaluation de l'entretien #${workspace.session_id}`}
      description="Évaluez chaque critère actif et générez le rapport de compétences."
    >
      {error && (
        <div className="mb-6 rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm font-medium text-rose-700">
          {error}
        </div>
      )}

      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Candidat</h3>
          <p className="text-sm text-slate-600">
            {workspace.candidate_name || workspace.candidate_email}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {workspace.answer_count}/{workspace.total_questions} réponses soumises
          </p>
        </div>

        <div className="space-y-4">
          {criteria.map((criterion) => (
            <div key={criterion.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-start justify-between gap-3 mb-3">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold text-slate-900 truncate">
                    {criterion.name}
                  </h4>
                  <p className="text-xs text-slate-500 mt-1">
                    Maximum : {criterion.max_score}
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-600">
                  Poids : {criterion.max_score}
                </span>
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
                  Note (0 à {criterion.max_score})
                </label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    max={criterion.max_score}
                    value={localScores[criterion.id] ?? ""}
                    onChange={(e) => handleScoreChange(criterion.id, e.target.value)}
                    className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm font-medium text-slate-800 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                    placeholder="Entrez la note..."
                    disabled={submitting}
                    autoComplete="off"
                  />
                </div>
                <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
                  Commentaire (optionnel)
                </label>
                <textarea
                  value={localComments[criterion.id] ?? ""}
                  onChange={(e) => handleCommentChange(criterion.id, e.target.value)}
                  placeholder="Commentaire optionnel..."
                  className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm text-slate-700 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
                  rows={2}
                  disabled={submitting}
                />
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-3">Résumé</h3>
          <div className="space-y-2">
            <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
              Points forts
            </label>
            <textarea
              value={strengths}
              onChange={(e) => setStrengths(e.target.value)}
              placeholder="Points forts de l'entretien..."
              className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm text-slate-700 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
              rows={2}
            />
          </div>
          <div className="space-y-2 mt-3">
            <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
              Points à améliorer
            </label>
            <textarea
              value={areasForImprovement}
              onChange={(e) => setAreasForImprovement(e.target.value)}
              placeholder="Points à améliorer..."
              className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm text-slate-700 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
              rows={2}
            />
          </div>
          <div className="space-y-2 mt-3">
            <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1">
              Commentaires généraux
            </label>
            <textarea
              value={generalComments}
              onChange={(e) => setGeneralComments(e.target.value)}
              placeholder="Commentaires généraux..."
              className="w-full rounded-xl border border-slate-200 bg-white py-3.5 px-4 text-sm text-slate-700 shadow-sm transition focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 placeholder:text-slate-400"
              rows={2}
            />
          </div>
        </div>

        <div className="flex gap-3 pt-6">
          <button
            onClick={() => {
              const payload: CreateEvaluationPayload = {
                criterion_scores: criteria.map((c) => ({
                  criterion_id: c.id,
                  score: localScores[c.id] ?? 0,
                  comment: localComments[c.id] ?? "",
                })),
                strengths: strengths,
                areas_for_improvement: areasForImprovement,
                comments: generalComments,
              };
              handleSubmit(payload);
            }}
            className="flex-1 candidate-primary-button rounded-xl px-5 py-3 text-sm font-semibold"
            disabled={submitting}
          >
            {submitting ? "Enregistrement..." : "Évaluer"}
          </button>
          <button
            onClick={handleBack}
            className="candidate-secondary-button rounded-xl px-5 py-3 text-sm font-semibold"
            disabled={submitting}
          >
            Annuler
          </button>
        </div>
      </div>
    </EvaluatorPage>
  );
}

interface CreateEvaluationPayload {
  criterion_scores: Array<{ criterion_id: number; score: number; comment?: string }>;
  strengths?: string;
  areas_for_improvement?: string;
  comments?: string;
}