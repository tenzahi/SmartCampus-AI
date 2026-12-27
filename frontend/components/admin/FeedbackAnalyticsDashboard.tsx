"use client";

import Link from "next/link";
import { useFeedbackAnalyticsSummary, useFeedbackAnalyticsTrend, useFeedbackAnalyticsReasons, type FeedbackAnalyticsTrendPoint } from "@/lib/feedbackAnalytics";
import type { FeedbackReasonCode } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import type { WorkspaceIconName } from "@/components/WorkspaceIcon";
import { HeroBanner } from "@/components/ui/Showcase";
import { AdminEmptyState, AdminNotice, AdminPanel, AdminSkeleton, AdminStatCard } from "@/components/admin/AdminUI";

const reasonLabels: Record<string, string> = {
  incorrect: "Information incorrecte",
  incomplete: "Réponse incomplète",
  irrelevant: "Réponse hors sujet",
};

const reasonIcons: Record<string, WorkspaceIconName> = {
  incorrect: "activity",
  incomplete: "calendar",
  irrelevant: "chart",
};

export default function FeedbackAnalyticsPage() {
  const { token } = useAuth();
  const {
    data: summary,
    isLoading: summaryLoading,
    error: summaryError,
  } = useFeedbackAnalyticsSummary(token ?? null);
  const { data: trend, isLoading: trendLoading } = useFeedbackAnalyticsTrend(token ?? null);
  const {
    data: reasons,
    isLoading: reasonsLoading,
  } = useFeedbackAnalyticsReasons(token ?? null);

  const loading = summaryLoading || trendLoading || reasonsLoading;
  const error = summaryError;

  const total = summary?.total ?? 0;
  const useful = summary?.useful ?? 0;
  const notUseful = summary?.not_useful ?? 0;
  const reasonMap = reasons?.reasons ?? { incorrect: 0, incomplete: 0, irrelevant: 0 };
  const reasonTotal = reasonMap.incorrect + reasonMap.incomplete + reasonMap.irrelevant;
  const trendPoints = trend?.trend ?? [];

  return (
    <div className="space-y-7">
      <HeroBanner
        eyebrow="Statistiques des feedbacks"
        title="Analyse des retours candidats"
        description="Consultez le volume global, la répartition utile / non utile, les motifs de signalement et l’évolution temporelle des feedbacks."
        actions={
          <Link
            href="/responsable/feedback-analyses"
            className="sc-btn-light rounded-full px-5 py-2.5 text-sm font-semibold"
          >
            Voir les analyses d&apos;IA
          </Link>
        }
      />

      {error && (
        <AdminNotice tone="error">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p>{error.message}</p>
            <button
              type="button"
              onClick={() => void window.location.reload()}
              className="w-fit font-semibold underline underline-offset-2"
            >
              Réessayer
            </button>
          </div>
        </AdminNotice>
      )}

      <section aria-label="Indicateurs globaux" className="grid gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {loading ? (
          [
            { label: "Total feedbacks", icon: "chart" as WorkspaceIconName },
            { label: "Feedbacks utiles", icon: "chart" as WorkspaceIconName },
            { label: "Feedbacks non utiles", icon: "activity" as WorkspaceIconName },
            { label: "Motifs signalés", icon: "calendar" as WorkspaceIconName },
          ].map((_, i) => (
            <AdminSkeleton key={i} className="h-28 rounded-2xl border border-slate-200/80 bg-white sm:h-32" />
          ))
        ) : error ? (
          <div className="col-span-full rounded-2xl border border-slate-200/80 bg-white">
            <AdminEmptyState icon="info" title="Indicateurs indisponibles" description="Les statistiques ne peuvent pas être chargées pour le moment." />
          </div>
        ) : (
          <>
            <AdminStatCard label="Total feedbacks" value={total} detail="Feedbacks candidats enregistrés" icon="chart" tone="indigo" />
            <AdminStatCard label="Feedbacks utiles" value={useful} detail={total > 0 ? `${Math.round((useful / total) * 100)}% du total` : "0%"} icon="chart" tone="emerald" />
            <AdminStatCard label="Feedbacks non utiles" value={notUseful} detail={total > 0 ? `${Math.round((notUseful / total) * 100)}% du total` : "0%"} icon="activity" tone="rose" />
            <AdminStatCard label="Motifs signalés" value={reasonTotal} detail={total > 0 ? `${Math.round((reasonTotal / total) * 100)}% ont un motif` : "0%"} icon="calendar" tone="amber" />
          </>
        )}
      </section>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <AdminPanel title="Répartition des motifs" description="Pourcentage des feedbacks non utiles par motif de signalement.">
          <div className="space-y-4">
            {(["incorrect", "incomplete", "irrelevant"] as const).map((code: FeedbackReasonCode) => {
              const count = reasonMap[code] ?? 0;
              const pct = reasonTotal > 0 ? Math.round((count / reasonTotal) * 100) : 0;
              return (
                <div key={code} className="flex items-center gap-4">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-50 text-slate-600">
                    <WorkspaceIcon name={reasonIcons[code]} className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900">{reasonLabels[code]}</p>
                    <p className="text-xs text-slate-500">{count} signalement{count > 1 ? "s" : ""}</p>
                  </div>
                  <div className="w-20 h-2 bg-slate-200 rounded-full overflow-hidden">
                    <div className={`h-full bg-indigo-600 transition-all duration-500`} style={{ width: `${Math.min(pct, 100)}%` }} />
                  </div>
                  <span className="shrink-0 text-xs font-semibold text-slate-700 w-8 text-right">{pct}%</span>
                </div>
              );
            })}
            {reasonTotal === 0 && (
              <AdminEmptyState icon="info" title="Aucun motif enregistré" description="Aucun feedback non utile avec motif n’a été recensé." />
            )}
          </div>
        </AdminPanel>

        <AdminPanel title="Évolution temporelle" description="Nombre de feedbacks par jour sur la période récente.">
          <div className="space-y-4">
            {loading || trendPoints.length === 0 ? (
              <AdminEmptyState icon="calendar" title="Aucune donnée temporelle" description="L’historique des feedbacks n’est pas encore disponible." />
            ) : (
              <div className="h-48 flex items-end gap-1 sm:gap-2">
                {trendPoints.map((point: FeedbackAnalyticsTrendPoint, i: number) => {
                  const max = Math.max(...trendPoints.map((p: FeedbackAnalyticsTrendPoint) => p.total));
                  const height = max > 0 ? (point.total / max) * 100 : 0;
                  return (
                    <div key={i} className="flex flex-col items-center justify-end w-full h-full gap-1.5" style={{ flex: 1 }}>
                      <div className="w-full bg-indigo-100 rounded-t-lg transition-all duration-500" style={{ height: `${height}%` }} />
                      <span className="text-xs text-slate-500 truncate w-full text-center">{new Date(point.date).toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" })}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </AdminPanel>
      </div>
    </div>
  );
}
