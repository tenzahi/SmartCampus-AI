"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState, type ReactNode } from "react";
import CandidatePage from "@/components/CandidatePage";
import { describeError, EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/catalogue/CatalogueStates";
import { ApiError, getMyInterviewReport, type CandidateInterviewReport } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

function formatDateTime(value: string | null): string {
  if (!value) return "Non renseignée";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Non renseignée" : new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeStyle: "short" }).format(date);
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-2 text-sm font-extrabold text-slate-900">{title}</h2>
      {children}
    </section>
  );
}

const STATE_LABEL = {
  in_progress: "Entretien en cours",
  awaiting_evaluation: "En attente d'évaluation",
  evaluated: "Rapport disponible",
} as const;

function CandidateInterviewReportContent() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { token } = useAuth();
  const [report, setReport] = useState<CandidateInterviewReport | null>(null);
  const [error, setError] = useState<{ message: string; notFound: boolean } | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setError(null);
    setReport(null);
    try {
      setReport(await getMyInterviewReport(sessionId, token));
    } catch (err) {
      setError({ message: describeError(err), notFound: err instanceof ApiError && err.status === 404 });
    }
  }, [sessionId, token]);

  useEffect(() => {
    // Différé : évite un setState synchrone dans l'effet (cf. page des rendez-vous).
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  return (
    <CandidatePage title="Rapport d'entretien" description="Votre évaluation, telle que transmise par l'établissement.">
      <div className="space-y-5">
        <Link href="/candidate/interview/reports" className="text-sm font-semibold text-indigo-600 hover:text-indigo-800">← Mes entretiens</Link>
        {error ? (
          error.notFound ? (
            <EmptyBlock title="Entretien introuvable.">Cet entretien n&apos;existe pas ou n&apos;est pas associé à votre compte.</EmptyBlock>
          ) : (
            <ErrorBlock message={error.message} onRetry={() => void load()} />
          )
        ) : !report ? (
          <LoadingBlock label="Chargement du rapport…" />
        ) : (
          <>
            <header className="rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-700 p-6 text-white">
              <p className="text-xs font-bold uppercase tracking-wide text-white/70">Entretien n° {report.session_id}</p>
              <h1 className="mt-1 text-xl font-extrabold">{STATE_LABEL[report.evaluation_status]}</h1>
              <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
                <div><dt className="text-white/70">Date</dt><dd className="font-semibold">{formatDateTime(report.interview_date)}</dd></div>
                <div><dt className="text-white/70">Terminé le</dt><dd className="font-semibold">{formatDateTime(report.completed_at)}</dd></div>
                <div><dt className="text-white/70">Questions répondues</dt><dd className="font-semibold">{report.answered_questions} / {report.total_questions}</dd></div>
              </dl>
            </header>

            <p role="status" className={`rounded-xl px-4 py-3 text-sm ${report.report_available ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}>
              {report.message}
            </p>

            {report.report_available && (
              <>
                {report.overall_score !== null && (
                  <Block title="Évaluation globale">
                    <p className="text-3xl font-extrabold text-indigo-700">
                      {report.overall_score}
                      {report.max_score !== null && <span className="text-lg font-semibold text-slate-500"> / {report.max_score}</span>}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">Rapport généré le {formatDateTime(report.generated_at)}</p>
                  </Block>
                )}
                {report.criteria.length > 0 && (
                  <Block title="Critères évalués">
                    <ul className="divide-y divide-slate-100">
                      {report.criteria.map((criterion) => (
                        <li key={criterion.name} className="py-3">
                          <div className="flex items-baseline justify-between gap-3">
                            <span className="text-sm font-semibold text-slate-800">{criterion.name}</span>
                            <span className="text-sm font-bold text-indigo-700">{criterion.score} / {criterion.max_score}</span>
                          </div>
                          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                            <div className="h-full rounded-full bg-indigo-500" style={{ width: `${criterion.max_score > 0 ? Math.min(100, (criterion.score / criterion.max_score) * 100) : 0}%` }} />
                          </div>
                          {criterion.comment && <p className="mt-1 text-sm text-slate-600">{criterion.comment}</p>}
                        </li>
                      ))}
                    </ul>
                  </Block>
                )}
                <div className="grid gap-5 md:grid-cols-2">
                  <Block title="Points forts">
                    <p className="whitespace-pre-line text-sm text-slate-700">{report.strengths?.trim() || <em className="text-slate-400">Non renseigné</em>}</p>
                  </Block>
                  <Block title="Recommandations et axes d'amélioration">
                    <p className="whitespace-pre-line text-sm text-slate-700">{report.areas_for_improvement?.trim() || <em className="text-slate-400">Non renseigné</em>}</p>
                  </Block>
                </div>
                <Block title="Commentaires de l'évaluateur">
                  <p className="whitespace-pre-line text-sm text-slate-700">{report.comments?.trim() || <em className="text-slate-400">Aucun commentaire</em>}</p>
                </Block>
              </>
            )}
          </>
        )}
      </div>
    </CandidatePage>
  );
}

export default function CandidateInterviewReportPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-label="Chargement du rapport d'entretien"
          className="min-h-[50vh] space-y-5 px-4 py-6 sm:px-6"
        >
          <span className="sr-only">Chargement du rapport d&apos;entretien…</span>
          <div aria-hidden="true" className="animate-pulse space-y-4">
            <div className="h-5 w-40 rounded bg-indigo-100" />
            <div className="h-36 rounded-2xl bg-gradient-to-br from-indigo-100 to-violet-100" />
            <div className="h-28 rounded-2xl border border-slate-200 bg-white" />
          </div>
        </div>
      }
    >
      <CandidateInterviewReportContent />
    </Suspense>
  );
}
