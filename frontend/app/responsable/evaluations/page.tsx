"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import EvaluatorPage from "@/components/EvaluatorPage";
import { useAuth } from "@/lib/AuthContext";
import {
  getEvaluations,
  getPendingEvaluations,
  type EvaluationSummary,
  type PendingEvaluation,
} from "@/lib/interviewEvaluation";

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function displayName(name: string | null, email: string) {
  return name?.trim() || email;
}

export default function EvaluationsPage() {
  const { token, isLoading } = useAuth();

  const [pending, setPending] = useState<PendingEvaluation[]>([]);
  const [evaluations, setEvaluations] = useState<EvaluationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [pendingItems, evaluationItems] = await Promise.all([
        getPendingEvaluations(token),
        getEvaluations(token),
      ]);
      setPending(pendingItems);
      setEvaluations(evaluationItems);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Impossible de charger les évaluations.",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!isLoading && token) {
      // Chargement initial déclenché à la disponibilité de la session.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      void load();
    }
  }, [isLoading, token, load]);

  const averageScore =
    evaluations.length > 0
      ? evaluations.reduce((total, item) => total + item.overall_score, 0) /
        evaluations.length
      : null;

  return (
    <EvaluatorPage
      title="Évaluations des entretiens"
      description="Analysez les entretiens terminés, notez chaque compétence et consultez les rapports générés."
    >
      {isLoading || loading ? (
        <div className="flex min-h-[16rem] flex-col items-center justify-center rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-indigo-500" />
          <p className="mt-4 text-sm text-slate-500">
            Chargement des entretiens...
          </p>
        </div>
      ) : error ? (
        <div className="rounded-2xl border border-rose-100 bg-rose-50 p-6 text-center">
          <p className="text-sm font-medium text-rose-700">{error}</p>
          <button
            type="button"
            onClick={() => void load()}
            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
          >
            Réessayer
          </button>
        </div>
      ) : (
        <div className="space-y-8">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                À évaluer
              </p>
              <p className="mt-2 text-3xl font-semibold text-slate-950">
                {pending.length}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Entretiens terminés en attente
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                Évaluations réalisées
              </p>
              <p className="mt-2 text-3xl font-semibold text-slate-950">
                {evaluations.length}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Rapports de compétences générés
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                Score moyen
              </p>
              <p className="mt-2 text-3xl font-semibold text-slate-950">
                {averageScore === null ? "—" : `${averageScore.toFixed(2)}/100`}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Moyenne des évaluations visibles
              </p>
            </div>
          </div>

          <section aria-labelledby="pending-heading" className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2
                  id="pending-heading"
                  className="text-lg font-semibold text-slate-950"
                >
                  Entretiens à évaluer
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Seuls les entretiens terminés sans évaluation apparaissent ici.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void load()}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
              >
                Actualiser
              </button>
            </div>

            {pending.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center shadow-sm">
                <p className="text-sm font-medium text-slate-700">
                  Aucun entretien en attente d&apos;évaluation.
                </p>
                <p className="mt-1 text-sm text-slate-500">
                  Les nouveaux entretiens terminés apparaîtront automatiquement
                  ici.
                </p>
              </div>
            ) : (
              <ul className="grid gap-4 md:grid-cols-2">
                {pending.map((item) => (
                  <li
                    key={item.session_id}
                    className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {displayName(item.candidate_name, item.candidate_email)}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          {item.candidate_email}
                        </p>
                      </div>
                      <span className="inline-flex shrink-0 rounded-full bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-700">
                        Entretien #{item.session_id}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2 text-xs text-slate-600">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1">
                        {item.answer_count}/{item.total_questions} réponses
                      </span>
                      <span className="rounded-full bg-slate-100 px-2.5 py-1">
                        Terminé le {formatDate(item.completed_at)}
                      </span>
                    </div>

                    <Link
                      href={`/responsable/evaluations/${item.session_id}`}
                      className="mt-auto inline-flex items-center justify-center rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
                    >
                      Évaluer cet entretien
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="evaluations-heading" className="space-y-4">
            <div>
              <h2
                id="evaluations-heading"
                className="text-lg font-semibold text-slate-950"
              >
                Évaluations récentes
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Rapports de compétences enregistrés et consultables.
              </p>
            </div>

            {evaluations.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center shadow-sm">
                <p className="text-sm font-medium text-slate-700">
                  Aucune évaluation enregistrée pour le moment.
                </p>
                <p className="mt-1 text-sm text-slate-500">
                  Commencez par évaluer un entretien terminé.
                </p>
              </div>
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <ul className="divide-y divide-slate-100">
                  {evaluations.map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {displayName(item.candidate_name, item.candidate_email)}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          Entretien #{item.session_id} · Évalué par{" "}
                          {displayName(item.evaluator_name, item.evaluator_email)}{" "}
                          le {formatDate(item.created_at)}
                        </p>
                      </div>

                      <div className="flex shrink-0 items-center gap-3">
                        <span className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-semibold text-indigo-700">
                          {item.overall_score.toFixed(2)}/100
                        </span>
                        {item.report_id ? (
                          <Link
                            href={`/responsable/reports/${item.report_id}`}
                            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
                          >
                            Voir le rapport
                          </Link>
                        ) : (
                          <Link
                            href={`/responsable/evaluations/${item.session_id}`}
                            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
                          >
                            Voir l&apos;entretien
                          </Link>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        </div>
      )}
    </EvaluatorPage>
  );
}
