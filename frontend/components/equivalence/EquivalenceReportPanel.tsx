"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  BadgeCheck,
  FileText,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";
import {
  EquivalenceReport,
  EquivalenceReportSummary,
  EquivalenceRequest,
  getEquivalenceReport,
  getEquivalenceRequest,
  listEquivalenceReports,
} from "@/lib/api";

function parseId(value: string) {
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

function formatDate(value: string | null) {
  if (!value) return "Non renseignée";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "long",
        timeStyle: "short",
      }).format(date);
}

function formatNumber(value: number | null, suffix = "") {
  return value === null
    ? "Non calculé"
    : `${new Intl.NumberFormat("fr-FR", {
        maximumFractionDigits: 2,
      }).format(value)}${suffix}`;
}

function reportStatusClass(status: EquivalenceReport["status"]) {
  const classes: Record<EquivalenceReport["status"], string> = {
    "à examiner": "bg-amber-50 text-amber-900 ring-amber-200",
    validé: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    refusé: "bg-rose-50 text-rose-800 ring-rose-200",
  };
  return classes[status];
}

function courseStatusLabel(
  status: EquivalenceReport["comparison"]["comparisons"][number]["status"],
) {
  const labels = {
    matched: "Correspondance élevée",
    partial: "Correspondance partielle",
    missing: "Non correspondante",
    insufficient_data: "Données insuffisantes",
  };
  return labels[status];
}

export default function EquivalenceReportPanel({
  requestId: requestIdValue,
  reportId: reportIdValue,
}: {
  requestId: string;
  reportId?: string;
}) {
  const { token, user } = useAuth();
  const router = useRouter();
  const requestId = parseId(requestIdValue);
  const requestedReportId = reportIdValue ? parseId(reportIdValue) : null;
  const [request, setRequest] = useState<EquivalenceRequest | null>(null);
  const [reports, setReports] = useState<EquivalenceReportSummary[]>([]);
  const [report, setReport] = useState<EquivalenceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadReport() {
      if (!token || requestId === null) {
        setError(
          requestId === null
            ? "L’identifiant du dossier est invalide."
            : "Votre session candidat est requise.",
        );
        setLoading(false);
        return;
      }
      if (reportIdValue !== undefined && requestedReportId === null) {
        setError("L’identifiant du rapport est invalide.");
        setLoading(false);
        return;
      }

      setLoading(true);
      setError("");
      try {
        const [requestData, reportData] = await Promise.all([
          getEquivalenceRequest(requestId, token),
          listEquivalenceReports(requestId, token),
        ]);
        if (!active) return;
        setRequest(requestData);
        setReports(reportData);
        const reportId = requestedReportId ?? reportData[0]?.id ?? null;
        if (reportId === null) {
          setReport(null);
          return;
        }
        const reportDataDetail = await getEquivalenceReport(
          requestId,
          reportId,
          token,
        );
        if (active) setReport(reportDataDetail);
      } catch (cause) {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Impossible de charger le rapport d’équivalence.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadReport();
    return () => {
      active = false;
    };
  }, [requestId, reportIdValue, requestedReportId, token]);

  const decisionLabel =
    report?.status === "validé"
      ? "Validé par le responsable"
      : report?.status === "refusé"
        ? "Refusé par le responsable"
        : "À examiner par le responsable";

  return (
    <CandidatePage
      title="Rapport d’équivalence"
      description="Consultez le résultat indicatif, les correspondances et la décision humaine enregistrée."
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href={`/candidate/equivalence/${requestIdValue}/comparison`}
            className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Retour à la comparaison
          </Link>
          {request && (
            <Link
              href={`/candidate/equivalence?request_id=${request.id}`}
              className="text-sm font-medium text-blue-700 hover:text-blue-900"
            >
              Dossier #{request.id} · {request.origin_degree}
            </Link>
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
        {loading && (
          <p role="status" className="flex items-center gap-2 text-sm text-slate-500">
            <LoaderCircle className="h-4 w-4 animate-spin" />
            Chargement du rapport…
          </p>
        )}
        {!loading && !error && !report && (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-10 text-center">
            <FileText className="mx-auto h-8 w-8 text-slate-400" />
            <p className="mt-3 font-medium text-slate-800">
              Aucun rapport n’est disponible pour ce dossier.
            </p>
            <p className="mt-1 text-sm text-slate-500">
              Lancez une comparaison puis générez le rapport correspondant.
            </p>
            <Link
              href={`/candidate/equivalence/${requestIdValue}/comparison`}
              className="mt-4 inline-flex min-h-10 items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
            >
              Accéder à la comparaison
            </Link>
          </div>
        )}
        {report && request && (
          <>
            {reports.length > 1 && (
              <label className="block max-w-xl text-sm font-medium text-slate-700">
                Rapports de ce dossier
                <select
                  value={report.id}
                  onChange={(event) => {
                    router.push(
                      `/candidate/equivalence/${requestIdValue}/report?report_id=${encodeURIComponent(event.target.value)}`,
                    );
                  }}
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-sm font-normal focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
                >
                  {reports.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.programme_name} · {formatDate(item.generated_at)} ·{" "}
                      {item.status}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 bg-gradient-to-r from-blue-50 via-white to-violet-50 p-5 sm:p-7">
                <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-[0.14em] text-blue-700">
                      SmartCampus AI · Rapport académique
                    </p>
                    <h2 className="mt-2 text-xl font-semibold text-slate-950">
                      Analyse d’équivalence
                    </h2>
                    <p className="mt-1 text-sm text-slate-600">
                      Rapport #{report.id} · généré le{" "}
                      {formatDate(report.generated_at)}
                    </p>
                  </div>
                  <span
                    className={`inline-flex w-fit items-center gap-2 rounded-full px-3 py-2 text-sm font-semibold ring-1 ${reportStatusClass(report.status)}`}
                  >
                    {report.status === "à examiner" ? (
                      <ShieldCheck className="h-4 w-4" />
                    ) : (
                      <BadgeCheck className="h-4 w-4" />
                    )}
                    {decisionLabel}
                  </span>
                </div>
              </div>

              <div className="grid gap-5 p-5 sm:grid-cols-2 sm:p-7">
                <section>
                  <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                    Informations du candidat
                  </h3>
                  <dl className="mt-3 space-y-2 text-sm">
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Nom</dt>
                      <dd className="font-medium text-slate-800">
                        {user?.full_name?.trim() || "Non renseigné"}
                      </dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Courriel</dt>
                      <dd className="font-medium text-slate-800">
                        {user?.email || "Non disponible"}
                      </dd>
                    </div>
                  </dl>
                </section>
                <section>
                  <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
                    Informations du dossier
                  </h3>
                  <dl className="mt-3 space-y-2 text-sm">
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Dossier</dt>
                      <dd className="font-medium text-slate-800">#{request.id}</dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Établissement d’origine</dt>
                      <dd className="font-medium text-slate-800">
                        {request.origin_institution}
                      </dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Diplôme / niveau</dt>
                      <dd className="font-medium text-slate-800">
                        {request.origin_degree} · {request.origin_level}
                      </dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Pays / année</dt>
                      <dd className="font-medium text-slate-800">
                        {request.origin_country}
                        {request.graduation_year
                          ? ` · ${request.graduation_year}`
                          : ""}
                      </dd>
                    </div>
                  </dl>
                </section>
              </div>

              <div className="border-t border-slate-100 px-5 py-5 sm:px-7">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-xl bg-blue-50 p-4">
                    <p className="text-xs font-medium text-blue-700">Programme cible</p>
                    <p className="mt-1 font-semibold text-blue-950">
                      {report.comparison.programme_name}
                    </p>
                    <p className="mt-1 text-xs text-blue-800">
                      {report.comparison.academic_year || "Année non précisée"}
                    </p>
                  </div>
                  <div className="rounded-xl bg-violet-50 p-4">
                    <p className="text-xs font-medium text-violet-700">
                      Taux indicatif
                    </p>
                    <p className="mt-1 text-xl font-semibold text-violet-950">
                      {formatNumber(report.comparison.overall_score, "%")}
                    </p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 p-4">
                    <p className="text-xs font-medium text-emerald-800">
                      Correspondances élevées
                    </p>
                    <p className="mt-1 text-xl font-semibold text-emerald-950">
                      {report.comparison.matched_count}
                    </p>
                  </div>
                  <div className="rounded-xl bg-amber-50 p-4">
                    <p className="text-xs font-medium text-amber-800">
                      Partielles / manquantes
                    </p>
                    <p className="mt-1 text-xl font-semibold text-amber-950">
                      {report.comparison.partial_count} /{" "}
                      {report.comparison.missing_count}
                    </p>
                  </div>
                </div>
                <p className="mt-4 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-sm leading-6 text-blue-950">
                  {report.comparison.decision_notice}
                </p>
              </div>

              <section className="border-t border-slate-100 px-5 py-5 sm:px-7">
                <h3 className="text-base font-semibold text-slate-900">
                  Tableau des correspondances
                </h3>
                {report.comparison.comparisons.length === 0 ? (
                  <p className="mt-3 rounded-xl bg-slate-50 px-4 py-4 text-sm text-slate-600">
                    Le rapport ne contient aucune paire de matières.
                  </p>
                ) : (
                  <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200">
                    <table className="min-w-[900px] w-full border-collapse text-left text-sm">
                      <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                        <tr>
                          <th className="px-3 py-3">Matière candidate</th>
                          <th className="px-3 py-3">Matière cible</th>
                          <th className="px-3 py-3">Crédits</th>
                          <th className="px-3 py-3">Heures</th>
                          <th className="px-3 py-3">Correspondance</th>
                          <th className="px-3 py-3">Explication</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {report.comparison.comparisons.map((item, index) => (
                          <tr
                            key={`${item.official_course_id}-${item.candidate_course_id ?? "none"}-${index}`}
                            className="align-top"
                          >
                            <td className="px-3 py-3 font-medium text-slate-800">
                              {item.candidate_course_name || "Aucune matière associée"}
                              {item.candidate_course_code
                                ? ` (${item.candidate_course_code})`
                                : ""}
                            </td>
                            <td className="px-3 py-3 font-medium text-slate-800">
                              {item.official_course_name}
                              {item.official_course_code
                                ? ` (${item.official_course_code})`
                                : ""}
                            </td>
                            <td className="whitespace-nowrap px-3 py-3 text-slate-700">
                              {formatNumber(item.candidate_credits)} /{" "}
                              {formatNumber(item.official_credits)}
                            </td>
                            <td className="whitespace-nowrap px-3 py-3 text-slate-700">
                              {formatNumber(item.candidate_hours)} /{" "}
                              {formatNumber(item.official_hours)}
                            </td>
                            <td className="px-3 py-3">
                              <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                                {courseStatusLabel(item.status)}
                              </span>
                              <p className="mt-1 text-xs text-slate-500">
                                {formatNumber(item.score, "%")}
                              </p>
                            </td>
                            <td className="min-w-64 px-3 py-3 text-xs leading-5 text-slate-600">
                              {item.explanation}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              {report.comparison.unmatched_candidate_courses.length > 0 && (
                <section className="border-t border-slate-100 px-5 py-5 sm:px-7">
                  <h3 className="text-base font-semibold text-slate-900">
                    Matières candidates sans correspondance attribuée
                  </h3>
                  <ul className="mt-3 grid gap-2 sm:grid-cols-2">
                    {report.comparison.unmatched_candidate_courses.map((course) => (
                      <li
                        key={course.candidate_course_id}
                        className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700"
                      >
                        {course.course_name || "Matière sans nom"}
                        {course.course_code ? ` · ${course.course_code}` : ""}
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              <section className="border-t border-slate-100 px-5 py-5 sm:px-7">
                <h3 className="text-base font-semibold text-slate-900">
                  Observations et recommandations disponibles
                </h3>
                {report.comparison.warnings.length > 0 ? (
                  <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-6 text-slate-700">
                    {report.comparison.warnings.map((warning, index) => (
                      <li key={`${index}-${warning}`}>{warning}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-slate-500">
                    Aucune observation n’est incluse dans ce rapport.
                  </p>
                )}
              </section>

              <section className="border-t border-slate-100 bg-slate-50/70 px-5 py-5 sm:px-7">
                <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                  <ShieldCheck className="h-5 w-5 text-blue-700" />
                  Décision humaine
                </h3>
                <p className="mt-2 text-sm font-medium text-slate-800">
                  {decisionLabel}
                </p>
                {report.decision_comment &&
                  report.decision_history.length === 0 && (
                  <p className="mt-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm leading-6 text-slate-700">
                    {report.decision_comment}
                  </p>
                  )}
                {report.decision_history.length > 0 ? (
                  <ol className="mt-4 space-y-3">
                    {report.decision_history.map((decision) => (
                      <li
                        key={decision.id}
                        className="rounded-xl border border-slate-200 bg-white p-4"
                      >
                        <p className="text-sm font-medium text-slate-800">
                          {decision.reviewer_name} · {decision.decision}
                        </p>
                        <p className="mt-1 text-xs text-slate-500">
                          {formatDate(decision.created_at)}
                        </p>
                        {decision.comment && (
                          <p className="mt-2 text-sm leading-6 text-slate-600">
                            {decision.comment}
                          </p>
                        )}
                      </li>
                    ))}
                  </ol>
                ) : report.status === "à examiner" ? (
                  <p className="mt-2 text-sm text-slate-600">
                    Aucune décision n’a encore été enregistrée. Seul le responsable habilité peut modifier ce statut.
                  </p>
                ) : null}
                <p className="mt-4 text-xs text-slate-500">
                  Ce rapport est consultatif. La décision affichée est en lecture seule pour le candidat.
                </p>
              </section>
            </section>
          </>
        )}
      </div>
    </CandidatePage>
  );
}
