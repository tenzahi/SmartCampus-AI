"use client";

import Link from "next/link";
import {
  useFeedbackAnalysisRuns,
  type FeedbackAnalysisRunRead,
} from "@/lib/feedbackAnalytics";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { HeroBanner } from "@/components/ui/Showcase";
import {
  AdminBadge,
  AdminEmptyState,
  AdminNotice,
  AdminPanel,
  AdminSkeleton,
} from "@/components/admin/AdminUI";

const statusLabels: Record<string, string> = {
  pending: "En attente",
  running: "En cours",
  completed: "Terminé",
  completed_with_errors: "Terminé avec erreurs",
  failed: "Échoué",
};

const statusTones: Record<string, "indigo" | "emerald" | "amber" | "rose" | "slate"> = {
  pending: "slate",
  running: "indigo",
  completed: "emerald",
  completed_with_errors: "amber",
  failed: "rose",
};

export default function FeedbackAnalysesListPage() {
  const { token } = useAuth();
  const { data, isLoading, error } = useFeedbackAnalysisRuns(token ?? null);

  const loading = isLoading;
  const runs: FeedbackAnalysisRunRead[] = data?.items ?? [];
  const total = data?.total ?? 0;

  return (
    <div className="space-y-7">
      <HeroBanner
        eyebrow="Analyses des feedbacks"
        title="Historique des runs d’analyse"
        description="Consultez la liste paginée des runs d’analyse Gemma, leur statut et les statistiques analysés / échoués / ignorés."
        actions={
          <Link
            href="/admin/dashboard"
            className="sc-btn-light rounded-full px-5 py-2.5 text-sm font-semibold"
          >
            Retour au tableau de bord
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

      <AdminPanel
        title="Runs d’analyse"
        description={`${total} run${total > 1 ? "s" : ""} trouvé${total > 1 ? "s" : ""}`}
      >
        <div className="overflow-x-auto">
          {loading ? (
            <div className="space-y-2 p-5">
              {[0, 1, 2, 3].map((i) => (
                <AdminSkeleton key={i} className="h-20 rounded-xl border border-slate-200/80 bg-white" />
              ))}
            </div>
          ) : runs.length === 0 ? (
            <AdminEmptyState icon="layers" title="Aucun run d’analyse" description="Aucun run d’analyse n’a été exécuté pour le moment." />
          ) : (
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3.5 pr-4">ID</th>
                  <th className="py-3.5 pr-4">Statut</th>
                  <th className="py-3.5 pr-4">Modèle / Prompt</th>
                  <th className="py-3.5 pr-4">Feedbacks</th>
                  <th className="py-3.5 pr-4">Analysés / Échoués / Ignorés</th>
                  <th className="py-3.5 pr-4">Date</th>
                  <th className="py-3.5 text-right">Détail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {runs.map((run) => (
                  <tr key={run.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 pr-4 font-medium text-[#172033]">#{run.id}</td>
                    <td className="py-3.5 pr-4">
                      <AdminBadge tone={statusTones[run.status] ?? "slate"}>
                        {statusLabels[run.status] ?? run.status}
                      </AdminBadge>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-600">
                      <p className="text-sm font-medium text-slate-900">{run.model_name}</p>
                      <p className="text-xs text-slate-500">v{run.prompt_version}</p>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-600">{run.input_feedback_count}</td>
                    <td className="py-3.5 pr-4 text-slate-600">
                      {run.analyzed_count} / {run.failed_count} / {run.skipped_count}
                    </td>
                    <td className="py-3.5 pr-4 text-slate-600">
                      {new Date(run.created_at).toLocaleString("fr-FR", {
                        day: "2-digit",
                        month: "2-digit",
                        year: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="py-3.5 text-right">
                      <Link
                        href={`/admin/feedback-analyses/${run.id}`}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
                      >
                        Voir le détail
                        <span aria-hidden="true">→</span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </AdminPanel>
    </div>
  );
}
