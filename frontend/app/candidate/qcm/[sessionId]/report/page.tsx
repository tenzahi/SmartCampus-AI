"use client";

import Link from "next/link";
import { Suspense, use, useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Award, CheckCircle2, TrendingUp } from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";
import { getInterviewReport, InterviewReport } from "@/lib/interviewApi";

function InterviewReportContent({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  const { sessionId: rawId } = use(params);
  const sessionId = Number(rawId);
  const { token } = useAuth();

  const [report, setReport] = useState<InterviewReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const isInvalidId = !Number.isInteger(sessionId) || sessionId < 1;

  useEffect(() => {
    if (!token || isInvalidId) return;
    let active = true;
    getInterviewReport(sessionId, token)
      .then((data) => {
        if (active) setReport(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de charger le rapport d'évaluation."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId, token]);

  return (
    <CandidatePage
      title="Rapport d'évaluation"
      description="Synthèse de votre entretien intelligent."
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Rapport d&apos;évaluation
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Synthèse de votre entretien intelligent
            </p>
          </div>
          <Link
            href="/candidate/dashboard"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Retour à mon espace candidat
          </Link>
        </div>

        {loading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            Chargement du rapport...
          </div>
        )}

        {!loading && error && (
          <div
            role="alert"
            className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        {!loading && report && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex items-center gap-2 text-xs font-medium uppercase text-slate-500">
                  <Award className="h-4 w-4 text-indigo-600" />
                  Niveau estimé
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {report.estimated_level}
                </p>
              </div>
              {report.score !== null && report.score !== undefined && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="text-xs font-medium uppercase text-slate-500">
                    Score
                  </div>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {report.score}
                    {report.max_score ? ` / ${report.max_score}` : ""}
                  </p>
                </div>
              )}
            </div>

            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">
                Synthèse de l&apos;évaluation
              </h2>
              <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">
                {report.summary}
              </p>
            </section>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex items-center gap-2 mb-3">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  <h2 className="text-base font-semibold text-slate-900">
                    Points forts et compétences maîtrisées
                  </h2>
                </div>
                <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700">
                  {[...report.mastered_skills, ...report.strengths].map(
                    (item, idx) => (
                      <li key={idx}>{item}</li>
                    )
                  )}
                </ul>
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex items-center gap-2 mb-3">
                  <TrendingUp className="h-5 w-5 text-amber-600" />
                  <h2 className="text-base font-semibold text-slate-900">
                    Points à améliorer
                  </h2>
                </div>
                <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700">
                  {report.improvements.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </section>
            </div>

            {report.unreliable_questions &&
              report.unreliable_questions.length > 0 && (
                <section className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
                  <div className="flex items-center gap-2 font-semibold mb-2">
                    <AlertTriangle className="h-4 w-4" />
                    Questions impossibles à évaluer de façon fiable
                  </div>
                  <ul className="list-disc pl-5 space-y-1">
                    {report.unreliable_questions.map((q) => (
                      <li key={q.question_id}>
                        {q.prompt || `Question #${q.question_id}`} : {q.reason}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
          </div>
        )}
      </div>
    </CandidatePage>
  );
}

export default function CandidateInterviewReportPage({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  return (
    <Suspense
      fallback={
        <CandidatePage
      title="Rapport d'évaluation"
      description="Synthèse de votre entretien intelligent."
    >
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            Chargement du rapport...
          </div>
        </CandidatePage>
      }
    >
      <InterviewReportContent params={params} />
    </Suspense>
  );
}
