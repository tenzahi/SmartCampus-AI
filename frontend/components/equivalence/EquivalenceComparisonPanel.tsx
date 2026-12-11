"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  FileText,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";
import {
  compareEquivalenceRequest,
  createEquivalenceReport,
  EquivalenceComparison,
  EquivalenceReportSummary,
  EquivalenceRequest,
  getEquivalenceReport,
  getEquivalenceRequest,
  listEquivalenceReports,
  listProgrammesPedagogiques,
  ProgrammePedagogique,
} from "@/lib/api";

function parseId(value: string) {
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

function numberLabel(value: number | null, suffix = "") {
  return value === null
    ? "Non calculé"
    : `${new Intl.NumberFormat("fr-FR", {
        maximumFractionDigits: 2,
      }).format(value)}${suffix}`;
}

function comparisonStatus(status: EquivalenceComparison["status"]) {
  const labels: Record<EquivalenceComparison["status"], string> = {
    compared: "Comparaison effectuée",
    no_candidate_courses: "Aucune matière candidate",
    insufficient_candidate_data: "Données insuffisantes",
    insufficient_catalogue: "Catalogue insuffisant",
  };
  return labels[status];
}

function matchStatus(status: EquivalenceComparison["comparisons"][number]["status"]) {
  const labels = {
    matched: "Correspondance élevée",
    partial: "Correspondance partielle",
    missing: "Non correspondante",
    insufficient_data: "Données insuffisantes",
  };
  return labels[status];
}

function matchStatusClass(status: EquivalenceComparison["comparisons"][number]["status"]) {
  const classes = {
    matched: "bg-emerald-50 text-emerald-800",
    partial: "bg-amber-50 text-amber-800",
    missing: "bg-rose-50 text-rose-800",
    insufficient_data: "bg-slate-100 text-slate-700",
  };
  return classes[status];
}

function formatReportDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" }).format(date);
}

export default function EquivalenceComparisonPanel({
  requestId: requestIdValue,
}: {
  requestId: string;
}) {
  const { token } = useAuth();
  const router = useRouter();
  const requestId = parseId(requestIdValue);
  const [request, setRequest] = useState<EquivalenceRequest | null>(null);
  const [programmes, setProgrammes] = useState<ProgrammePedagogique[]>([]);
  const [reports, setReports] = useState<EquivalenceReportSummary[]>([]);
  const [selectedProgrammeId, setSelectedProgrammeId] = useState("");
  const [comparison, setComparison] = useState<EquivalenceComparison | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [creatingReport, setCreatingReport] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    async function loadPage() {
      if (!token || requestId === null) {
        setError(
          requestId === null
            ? "L’identifiant du dossier est invalide."
            : "Votre session candidat est requise.",
        );
        setLoading(false);
        return;
      }

      setLoading(true);
      setError("");
      try {
        const [requestData, programmeData, reportData] = await Promise.all([
          getEquivalenceRequest(requestId, token),
          listProgrammesPedagogiques(token),
          listEquivalenceReports(requestId, token),
        ]);
        if (!active) return;
        const activeProgrammes = programmeData.filter((programme) => programme.actif);
        setRequest(requestData);
        setProgrammes(activeProgrammes);
        setReports(reportData);

        const latestReport = reportData[0];
        const preferredProgrammeId =
          activeProgrammes.find(
            (programme) =>
              programme.id === latestReport?.programme_pedagogique_id,
          )?.id ?? activeProgrammes[0]?.id;
        if (preferredProgrammeId !== undefined) {
          setSelectedProgrammeId(String(preferredProgrammeId));
        }
        if (latestReport) {
          const savedReport = await getEquivalenceReport(
            requestId,
            latestReport.id,
            token,
          );
          if (active) setComparison(savedReport.comparison);
        }
      } catch (cause) {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Impossible de charger le dossier et le catalogue.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadPage();
    return () => {
      active = false;
    };
  }, [requestId, token]);

  async function runComparison() {
    if (!token || requestId === null || !selectedProgrammeId || comparing) return;
    setComparing(true);
    setError("");
    setNotice("");
    setComparison(null);
    try {
      const result = await compareEquivalenceRequest(
        requestId,
        Number(selectedProgrammeId),
        token,
      );
      setComparison(result);
      setNotice("La comparaison a été calculée par le service académique.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de comparer les matières.",
      );
    } finally {
      setComparing(false);
    }
  }

  async function generateReport() {
    if (!token || requestId === null || !comparison || creatingReport) return;
    setCreatingReport(true);
    setError("");
    try {
      const report = await createEquivalenceReport(
        requestId,
        comparison.programme_pedagogique_id,
        token,
      );
      router.push(
        `/candidate/equivalence/${requestId}/report?report_id=${report.id}`,
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de générer le rapport.",
      );
    } finally {
      setCreatingReport(false);
    }
  }

  const officialCount = comparison?.official_course_count ?? 0;
  const matchedWidth =
    officialCount > 0 && comparison
      ? (comparison.matched_count / officialCount) * 100
      : 0;
  const partialWidth =
    officialCount > 0 && comparison
      ? (comparison.partial_count / officialCount) * 100
      : 0;
  const missingWidth =
    officialCount > 0 && comparison
      ? (comparison.missing_count / officialCount) * 100
      : 0;
  const insufficientWidth = Math.max(
    0,
    100 - matchedWidth - partialWidth - missingWidth,
  );

  return (
    <CandidatePage
      title="Comparaison académique"
      description="Consultez les correspondances calculées par le service métier entre vos matières et un programme pédagogique actif."
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href={`/candidate/equivalence?request_id=${requestIdValue}`}
            className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Retour au dossier
          </Link>
          {request && (
            <span className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800">
              Dossier #{request.id} · {request.origin_degree}
            </span>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
            <label className="text-sm font-semibold text-slate-800">
              Programme pédagogique cible
              <select
                value={selectedProgrammeId}
                onChange={(event) => {
                  setSelectedProgrammeId(event.target.value);
                  setComparison(null);
                  setNotice("");
                }}
                disabled={loading || programmes.length === 0}
                className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-sm font-normal text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
              >
                {programmes.length === 0 ? (
                  <option value="">Aucun programme actif disponible</option>
                ) : (
                  programmes.map((programme) => (
                    <option key={programme.id} value={programme.id}>
                      {programme.nom} · {programme.niveau_etude} ·{" "}
                      {programme.annee_academique}
                    </option>
                  ))
                )}
              </select>
            </label>
            <button
              type="button"
              disabled={
                loading ||
                comparing ||
                !selectedProgrammeId ||
                programmes.length === 0
              }
              onClick={() => void runComparison()}
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-700 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {comparing ? (
                <LoaderCircle className="h-4 w-4 animate-spin" />
              ) : (
                <RefreshCw className="h-4 w-4" />
              )}
              {comparing ? "Comparaison…" : "Lancer la comparaison"}
            </button>
          </div>
          {loading && (
            <p role="status" className="mt-4 text-sm text-slate-500">
              Chargement du dossier, du catalogue et des rapports…
            </p>
          )}
          {!loading && programmes.length === 0 && (
            <p className="mt-4 rounded-xl border border-amber-100 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              Aucun programme pédagogique actif n’est disponible dans le catalogue.
            </p>
          )}
          <p className="mt-3 text-xs leading-5 text-slate-500">
            Le taux indicatif et les correspondances sont calculés par le backend. Ils ne constituent pas une décision d’équivalence.
          </p>
        </section>

        {comparison && (
          <>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                <div>
                  <div className="flex items-center gap-2 text-blue-700">
                    <BarChart3 className="h-5 w-5" />
                    <h2 className="text-lg font-semibold text-slate-900">
                      Résultat de la comparaison
                    </h2>
                  </div>
                  <p className="mt-1 text-sm text-slate-500">
                    {comparison.programme_name}
                    {comparison.academic_year
                      ? ` · ${comparison.academic_year}`
                      : ""}
                  </p>
                  <p className="mt-2 inline-flex rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                    {comparisonStatus(comparison.status)}
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-xl bg-blue-50 px-4 py-3">
                    <p className="text-xs font-medium text-blue-700">Taux indicatif</p>
                    <p className="mt-1 text-xl font-semibold text-blue-950">
                      {numberLabel(comparison.overall_score, "%")}
                    </p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 px-4 py-3">
                    <p className="text-xs font-medium text-emerald-800">Élevées</p>
                    <p className="mt-1 text-xl font-semibold text-emerald-950">
                      {comparison.matched_count}
                    </p>
                  </div>
                  <div className="rounded-xl bg-amber-50 px-4 py-3">
                    <p className="text-xs font-medium text-amber-800">Partielles</p>
                    <p className="mt-1 text-xl font-semibold text-amber-950">
                      {comparison.partial_count}
                    </p>
                  </div>
                  <div className="rounded-xl bg-rose-50 px-4 py-3">
                    <p className="text-xs font-medium text-rose-800">Manquantes</p>
                    <p className="mt-1 text-xl font-semibold text-rose-950">
                      {comparison.missing_count}
                    </p>
                  </div>
                </div>
              </div>

              {officialCount > 0 && (
                <div className="mt-5">
                  <div
                    aria-label="Répartition des matières du programme cible"
                    className="flex h-3 overflow-hidden rounded-full bg-slate-100"
                  >
                    <span
                      className="bg-emerald-500"
                      style={{ width: `${matchedWidth}%` }}
                    />
                    <span
                      className="bg-amber-400"
                      style={{ width: `${partialWidth}%` }}
                    />
                    <span
                      className="bg-rose-400"
                      style={{ width: `${missingWidth}%` }}
                    />
                    <span
                      className="bg-slate-300"
                      style={{ width: `${insufficientWidth}%` }}
                    />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600">
                    <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-emerald-500" />Correspondances élevées</span>
                    <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400" />Correspondances partielles</span>
                    <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-rose-400" />Matières non correspondantes</span>
                    <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-slate-300" />Données insuffisantes</span>
                  </div>
                </div>
              )}
              <p className="mt-4 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-sm leading-6 text-blue-950">
                {comparison.decision_notice}
              </p>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="mb-4">
                <h2 className="text-lg font-semibold text-slate-900">
                  Détail des correspondances
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {comparison.candidate_course_count} matière(s) candidate(s) ·{" "}
                  {comparison.official_course_count} matière(s) au programme cible
                </p>
              </div>
              {comparison.comparisons.length === 0 ? (
                <p className="rounded-xl bg-slate-50 px-4 py-5 text-sm text-slate-600">
                  Le backend n’a fourni aucune paire de matières pour cette comparaison.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="min-w-[1050px] w-full border-collapse text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3">Matière du candidat</th>
                        <th className="px-3 py-3">Matière cible</th>
                        <th className="px-3 py-3">Crédits candidat / cible</th>
                        <th className="px-3 py-3">Heures candidat / cible</th>
                        <th className="px-3 py-3">Niveau de correspondance</th>
                        <th className="px-3 py-3">Justification</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {comparison.comparisons.map((item, index) => (
                        <tr
                          key={`${item.official_course_id}-${item.candidate_course_id ?? "none"}-${index}`}
                          className="align-top"
                        >
                          <td className="px-3 py-3">
                            <p className="font-medium text-slate-900">
                              {item.candidate_course_name || "Aucune matière associée"}
                            </p>
                            {item.candidate_course_code && (
                              <p className="mt-1 text-xs text-slate-500">
                                {item.candidate_course_code}
                              </p>
                            )}
                          </td>
                          <td className="px-3 py-3">
                            <p className="font-medium text-slate-900">
                              {item.official_course_name}
                            </p>
                            {item.official_course_code && (
                              <p className="mt-1 text-xs text-slate-500">
                                {item.official_course_code}
                              </p>
                            )}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-slate-700">
                            {numberLabel(item.candidate_credits)} /{" "}
                            {numberLabel(item.official_credits)}
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 text-slate-700">
                            {numberLabel(item.candidate_hours)} /{" "}
                            {numberLabel(item.official_hours)}
                          </td>
                          <td className="px-3 py-3">
                            <span
                              className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${matchStatusClass(item.status)}`}
                            >
                              {matchStatus(item.status)}
                            </span>
                            <p className="mt-1 text-xs text-slate-500">
                              Score : {numberLabel(item.score, "%")}
                            </p>
                          </td>
                          <td className="min-w-64 px-3 py-3 text-xs leading-5 text-slate-600">
                            {item.explanation}
                            {item.criteria.length > 0 && (
                              <details className="mt-2">
                                <summary className="cursor-pointer font-medium text-blue-700">
                                  Voir les critères
                                </summary>
                                <ul className="mt-2 space-y-1">
                                  {item.criteria.map((criterion) => (
                                    <li key={criterion.criterion}>
                                      {criterion.criterion} —{" "}
                                      {numberLabel(criterion.score, "%")}:{" "}
                                      {criterion.explanation}
                                    </li>
                                  ))}
                                </ul>
                              </details>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {comparison.unmatched_candidate_courses.length > 0 && (
                <div className="mt-5 rounded-xl border border-slate-200 p-4">
                  <h3 className="font-semibold text-slate-900">
                    Matières candidates sans correspondance attribuée
                  </h3>
                  <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                    {comparison.unmatched_candidate_courses.map((course) => (
                      <li
                        key={course.candidate_course_id}
                        className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700"
                      >
                        {course.course_name || "Matière sans nom"}
                        {course.course_code ? ` · ${course.course_code}` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {comparison.incomplete_candidate_courses.length > 0 && (
                <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
                  <h3 className="font-semibold text-amber-950">
                    Lignes extraites incomplètes
                  </h3>
                  <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                    {comparison.incomplete_candidate_courses.map((course) => (
                      <li
                        key={course.candidate_course_id}
                        className="rounded-lg bg-white/70 px-3 py-2 text-sm text-amber-900"
                      >
                        {course.course_name || "Matière sans nom"} · Doc. matière #
                        {course.candidate_course_id}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            {comparison.warnings.length > 0 && (
              <section className="rounded-2xl border border-amber-200 bg-amber-50 p-5 sm:p-6">
                <h2 className="font-semibold text-amber-950">
                  Observations du service de comparaison
                </h2>
                <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-6 text-amber-900">
                  {comparison.warnings.map((warning, index) => (
                    <li key={`${index}-${warning}`}>{warning}</li>
                  ))}
                </ul>
              </section>
            )}

            <div className="flex flex-col gap-3 sm:flex-row sm:justify-end">
              <button
                type="button"
                disabled={creatingReport}
                onClick={() => void generateReport()}
                className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-700 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-wait disabled:opacity-60"
              >
                {creatingReport ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                ) : (
                  <FileText className="h-4 w-4" />
                )}
                {creatingReport ? "Génération…" : "Générer le rapport"}
              </button>
            </div>
          </>
        )}

        {reports.length > 0 && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <h2 className="text-lg font-semibold text-slate-900">
              Rapports enregistrés
            </h2>
            <ul className="mt-3 divide-y divide-slate-100">
              {reports.map((report) => (
                <li
                  key={report.id}
                  className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <span>
                    <span className="block text-sm font-medium text-slate-800">
                      {report.programme_name}
                    </span>
                    <span className="text-xs text-slate-500">
                      Généré le {formatReportDate(report.generated_at)} · Statut :{" "}
                      {report.status}
                    </span>
                  </span>
                  <Link
                    href={`/candidate/equivalence/${requestIdValue}/report?report_id=${report.id}`}
                    className="inline-flex min-h-9 items-center gap-1 self-start rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50 sm:self-auto"
                  >
                    Consulter le rapport
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}

        {!comparison && !loading && reports.length === 0 && (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-10 text-center">
            <BarChart3 className="mx-auto h-8 w-8 text-slate-400" />
            <p className="mt-3 font-medium text-slate-800">
              Aucune comparaison enregistrée dans ce dossier.
            </p>
            <p className="mt-1 text-sm text-slate-500">
              Choisissez un programme cible actif pour lancer une comparaison.
            </p>
          </div>
        )}
      </div>
    </CandidatePage>
  );
}
