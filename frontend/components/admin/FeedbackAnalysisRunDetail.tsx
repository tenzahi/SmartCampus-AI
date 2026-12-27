"use client";

import { use } from "react";
import Link from "next/link";
import {
  useFeedbackAnalysisRun,
  type FeedbackAnalysisRunDetail,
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
  AdminStatCard,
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

const itemStatusLabels: Record<string, string> = {
  pending: "En attente",
  analyzed: "Analysé",
  failed: "Échoué",
  skipped: "Ignoré",
};

const itemStatusTones: Record<string, "indigo" | "emerald" | "rose" | "slate"> = {
  pending: "slate",
  analyzed: "emerald",
  failed: "rose",
  skipped: "slate",
};

type FeedbackAnalysisRunDetailPageProps = {
  params: Promise<{ runId: string }>;
};

export default function FeedbackAnalysisRunDetailPage({
  params,
}: FeedbackAnalysisRunDetailPageProps) {
  const { runId: rawId } = use(params);
  const runId = Number(rawId);
  const { token } = useAuth();
  const { data, isLoading, error } = useFeedbackAnalysisRun(
    runId > 0 ? runId : null,
    token ?? null,
  );

  const run: FeedbackAnalysisRunDetail | undefined = data;

  return (
    <div className="space-y-7">
      <HeroBanner
        eyebrow="Analyse des feedbacks"
        title={`Run d’analyse #${runId > 0 ? runId : "—"}`}
        description="Consultez le détail du run d’analyse Gemma : résumé global, recommandations, problèmes récurrents et détails des items."
        actions={
          <>
            <Link
              href="/admin/feedback-analyses"
              className="sc-btn-light rounded-full px-5 py-2.5 text-sm font-semibold"
            >
              Retour à la liste
            </Link>
          </>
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

      {isLoading ? (
        <div className="space-y-4 p-5">
          {[0, 1, 2, 3].map((i: number) => (
            <AdminSkeleton
              key={i}
              className="h-28 rounded-2xl border border-slate-200/80 bg-white"
            />
          ))}
        </div>
      ) : !run ? (
        <AdminEmptyState
          icon="layers"
          title="Run introuvable"
          description="Le run d’analyse demandé n’a pas été trouvé."
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <AdminStatCard
              label="Statut"
              value={statusLabels[run.status] ?? run.status}
              detail="État du run d’analyse"
              icon="activity"
              tone={statusTones[run.status] ?? "slate"}
            />
            <AdminStatCard
              label="Modèle"
              value={run.model_name}
              detail={`Prompt v${run.prompt_version}`}
              icon="book"
              tone="indigo"
            />
            <AdminStatCard
              label="Analysés"
              value={run.analyzed_count}
              detail={
                run.input_feedback_count > 0
                  ? `${Math.round((run.analyzed_count / run.input_feedback_count) * 100)}%`
                  : "0%"
              }
              icon="check"
              tone="emerald"
            />
            <AdminStatCard
              label="Échoués / Ignorés"
              value={run.failed_count + run.skipped_count}
              detail={`${run.failed_count} échoué${run.failed_count > 1 ? "s" : ""} / ${run.skipped_count} ignoré${run.skipped_count > 1 ? "s" : ""}`}
              icon="activity"
              tone={run.failed_count > 0 ? "rose" : "amber"}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <AdminPanel
              title="Résumé global"
              description="Synthèse produite par l’analyse IA des feedbacks."
            >
              {run.global_summary ? (
                <p className="text-sm leading-6 text-slate-600">{run.global_summary}</p>
              ) : (
                <p className="text-sm text-slate-500">
                  Aucun résumé global disponible.
                </p>
              )}
            </AdminPanel>

            <AdminPanel
              title="Recommandations"
              description="Actions recommandées suite à l’analyse."
            >
              {run.global_recommendations_json &&
              run.global_recommendations_json.length > 0 ? (
                <ul className="space-y-3 text-sm leading-6 text-slate-600">
                  {run.global_recommendations_json.map((rec: string, i: number) => (
                    <li key={i} className="flex gap-3">
                      <span className="flex shrink-0 items-center rounded-full bg-indigo-100 p-1 text-indigo-700">
                        <span className="text-[10px]">{i + 1}</span>
                      </span>
                      {rec}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">
                  Aucune recommandation disponible.
                </p>
              )}
            </AdminPanel>
          </div>

          <AdminPanel
            title="Problèmes récurrents"
            description="Catégies de problèmes identifiés par l’IA avec leur fréquence."
          >
            {run.recurring_problems_json &&
            run.recurring_problems_json.length > 0 ? (
              <div className="space-y-3">
                {run.recurring_problems_json.map(
                  (problem: Record<string, unknown>, i: number) => (
                    <div
                      key={i}
                      className="rounded-xl border border-slate-200 bg-white p-4"
                    >
                      <div className="flex justify-between items-start gap-3 mb-2">
                        <span className="font-semibold text-slate-900">
                          {String(problem.category ?? "")}
                        </span>
                        <AdminBadge tone="slate">
                          {String(problem.count ?? 0)} cas
                        </AdminBadge>
                      </div>
                      <p className="text-sm text-slate-600">
                        {String(problem.summary ?? "")}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {String(problem.recommended_action ?? "")}
                      </p>
                    </div>
                  ),
                )}
              </div>
            ) : (
              <p className="text-sm text-slate-500">
                Aucun problème récurrent identifié.
              </p>
            )}
          </AdminPanel>

          <AdminPanel
            title="Détail des items"
            description={
              `${run.items.length} feedback analysé${run.items.length > 1 ? "s" : ""}`
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pr-4">Feedback</th>
                    <th className="py-3 pr-4">Statut</th>
                    <th className="py-3 pr-4">Catégorie IA</th>
                    <th className="py-3 pr-4">Résumé du problème</th>
                    <th className="py-3 pr-4">Suggestion d’amélioration</th>
                    <th className="py-3 text-right">Erreur</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {run.items.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-slate-500">
                        Aucun item dans ce run.
                      </td>
                    </tr>
                  ) : (
                    run.items.map((item: FeedbackAnalysisRunDetail["items"][number]) => (
                      <tr
                        key={item.id}
                        className="hover:bg-slate-50/70 transition-colors"
                      >
                        <td className="py-3 pr-4 font-medium text-slate-900">
                          #{item.source_feedback_id}
                        </td>
                        <td className="py-3 pr-4">
                          <AdminBadge
                            tone={itemStatusTones[item.status] ?? "slate"}
                          >
                            {itemStatusLabels[item.status] ?? item.status}
                          </AdminBadge>
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {item.ai_category ? (
                            <span className="capitalize">
                              {item.ai_category.replace(/_/g, " ")}
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {item.problem_summary || (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {item.improvement_suggestion || (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="py-3 text-right text-slate-600">
                          {item.error_message ? (
                            <span className="text-xs font-medium text-rose-600">
                              {item.error_message}
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </AdminPanel>
        </>
      )}
    </div>
  );
}
