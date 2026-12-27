"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import { describeError, EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/catalogue/CatalogueStates";
import { listMyInterviews, type CandidateEvaluationStatus, type CandidateInterviewSummary } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

const STATUS_LABEL: Record<CandidateEvaluationStatus, { label: string; className: string }> = {
  in_progress: { label: "Entretien en cours", className: "bg-sky-50 text-sky-700" },
  awaiting_evaluation: { label: "En attente d'évaluation", className: "bg-amber-50 text-amber-700" },
  evaluated: { label: "Rapport disponible", className: "bg-emerald-50 text-emerald-700" },
};

function formatDateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Date non renseignée" : new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeStyle: "short" }).format(date);
}

export default function CandidateInterviewReportsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<CandidateInterviewSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setError(null);
    setItems(null);
    try {
      setItems(await listMyInterviews(token));
    } catch (err) {
      setError(describeError(err));
    }
  }, [token]);

  useEffect(() => {
    // Différé : évite un setState synchrone dans l'effet (cf. page des rendez-vous).
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  return (
    <CandidatePage title="Mes entretiens et rapports" description="Consultez l'état de vos entretiens et, lorsqu'il est disponible, votre rapport d'évaluation.">
      {error ? (
        <ErrorBlock message={error} onRetry={() => void load()} />
      ) : items === null ? (
        <LoadingBlock label="Chargement de vos entretiens…" />
      ) : items.length === 0 ? (
        <EmptyBlock title="Vous n'avez pas encore passé d'entretien.">
          <Link href="/candidate/interview" className="font-semibold text-indigo-600 hover:text-indigo-800">Passer mon entretien →</Link>
        </EmptyBlock>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => {
            const status = STATUS_LABEL[item.evaluation_status];
            return (
              <li key={item.session_id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div>
                  <p className="text-sm font-bold text-slate-900">Entretien n° {item.session_id}</p>
                  <p className="text-xs text-slate-500">{formatDateTime(item.started_at)} · {item.total_questions} question{item.total_questions > 1 ? "s" : ""}</p>
                  <span className={`mt-2 inline-block rounded-full px-3 py-1 text-[11px] font-bold ${status.className}`}>{status.label}</span>
                </div>
                <Link href={`/candidate/interview/reports/${item.session_id}`}
                  className="rounded-full bg-indigo-600 px-5 py-2 text-xs font-bold text-white transition hover:bg-indigo-700">
                  {item.report_available ? "Consulter le rapport" : "Voir le statut"}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </CandidatePage>
  );
}
