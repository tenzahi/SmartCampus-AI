"use client";

import { Suspense } from "react";
import { useAuth } from "@/lib/AuthContext";
import EvaluatorPage from "@/components/EvaluatorPage";
import { useRouter, useParams } from "next/navigation";
import { useReport } from "@/lib/interviewEvaluation";

export default function ReportPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50">
          <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-sky-500" />
        </div>
      }
    >
      <ReportPageContent />
    </Suspense>
  );
}

function ReportPageContent() {
  const router = useRouter();
  const params = useParams();
  const reportId = Number(params.reportId);
  const { token } = useAuth();

  const { data: report, isLoading: reportLoading, error: reportError } = useReport(reportId, token);

  const handleBack = () => {
    router.push("/responsable/evaluations");
  };

  // Handle loading state
  if (reportLoading) {
    return (
      <EvaluatorPage title="Chargement..." description="Chargement du rapport...">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      </EvaluatorPage>
    );
  }

  // Handle error state
  if (reportError) {
    return (
      <EvaluatorPage title="Erreur" description="Erreur lors du chargement du rapport">
        <div className="mb-6 rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm font-medium text-rose-700">
          {reportError.message || "Erreur lors du chargement du rapport"}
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

  if (!report) {
    return (
      <EvaluatorPage title="Rapport introuvable" description="Le rapport demandé n&apos;existe pas.">
        <button
          onClick={handleBack}
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700"
        >
          Retour à la liste
        </button>
      </EvaluatorPage>
    );
  }

  const candidate = {
    full_name: report.candidate_name,
    email: report.candidate_email,
  };
  const evaluator = {
    full_name: report.evaluator_name,
    email: report.evaluator_email,
  };
  const interview = {
    session_id: report.session_id,
    completed_at: report.interview_completed_at ?? report.generated_at,
  };
  const evaluation = {
    overall_score: report.overall_score,
    strengths: report.strengths,
    areas_for_improvement: report.areas_for_improvement,
    comments: report.comments,
    session_id: report.session_id,
    criterion_scores: report.criterion_scores,
  };
  const scores = report.criterion_scores;

  return (
    <EvaluatorPage
      title={`Rapport de compétences - ${candidate.full_name || candidate.email}`}
      description="Rapport complet de l&apos;évaluation d&apos;entretien"
    >
      <div className="space-y-8">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Candidat</h3>
          <p className="text-sm text-slate-600">
            {candidate.full_name || candidate.email}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Entretien #{interview.session_id} · Terminé le {new Date(interview.completed_at).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" })}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Évaluateur</h3>
          <p className="text-sm text-slate-600">
            {evaluator.full_name || evaluator.email}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Rapport généré le {new Date(report.generated_at).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" })}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Note globale</h3>
          <div className="flex items-center gap-3">
            <span className="text-3xl font-bold text-indigo-700">
              {evaluation.overall_score.toFixed(2)}/100
            </span>
            <span className="text-sm text-slate-500">
              (pondérée sur {evaluation.criterion_scores.length} critères)
            </span>
          </div>
        </div>

        {evaluation.strengths && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-slate-900 mb-3">Points forts</h3>
            <p className="text-sm text-slate-600 whitespace-pre-wrap">
              {evaluation.strengths}
            </p>
          </div>
        )}

        {evaluation.areas_for_improvement && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-slate-900 mb-3">Points à améliorer</h3>
            <p className="text-sm text-slate-600 whitespace-pre-wrap">
              {evaluation.areas_for_improvement}
            </p>
          </div>
        )}

        {evaluation.comments && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-slate-900 mb-3">Commentaires généraux</h3>
            <p className="text-sm text-slate-600 whitespace-pre-wrap">
              {evaluation.comments}
            </p>
          </div>
        )}

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Détails des critères</h3>
          <div className="space-y-4">
            {scores.map((score) => (
              <div key={score.id} className="flex items-start justify-between gap-4 p-4 rounded-xl bg-slate-50 border border-slate-200">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold text-slate-900 truncate">
                    {score.criterion_name}
                  </h4>
                  <p className="text-xs text-slate-500 mt-1">
                    Maximum : {score.max_score} · Note : {score.score}
                  </p>
                </div>
                <div className="text-right">
                  <div className="text-sm font-medium text-indigo-700">
                    {((score.score / score.max_score) * 100).toFixed(2)}%
                  </div>
                  <div className="text-xs text-slate-500">
                    {score.score}/{score.max_score}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex gap-3 pt-6">
          <button
            onClick={() => router.push(`/responsable/evaluations/${evaluation.session_id}`)}
            className="candidate-secondary-button rounded-xl px-5 py-3 text-sm font-semibold"
          >
            Retour à l&apos;évaluation
          </button>
          <button
            onClick={() => window.print()}
            className="candidate-secondary-button rounded-xl px-5 py-3 text-sm font-semibold"
          >
            Imprimer
          </button>
        </div>
      </div>
    </EvaluatorPage>
  );
}