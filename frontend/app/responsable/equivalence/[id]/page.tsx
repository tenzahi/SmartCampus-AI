"use client";

import Link from "next/link";
import { ArrowLeft, CheckCircle2, FileText, History, XCircle } from "lucide-react";
import { Suspense, use, useEffect, useState } from "react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";
import {
  ApiError,
  decideEquivalenceReport,
  EquivalenceReport,
  EquivalenceReviewRequest,
  getEquivalenceReportForReview,
  getEquivalenceRequestForReview,
} from "@/lib/api";

function reportStatusLabel(status: string) {
  if (status === "validé") return "Validé";
  if (status === "refusé") return "Refusé";
  return "À examiner";
}

function reportStatusClass(status: string) {
  if (status === "validé") return "bg-emerald-50 text-emerald-700";
  if (status === "refusé") return "bg-red-50 text-red-700";
  return "bg-amber-50 text-amber-700";
}

function ResponsableEquivalenceDetailContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { token, isLoading: authLoading, authError } = useAuth();
  const requestId = Number(id);
  const validRequestId = Number.isInteger(requestId) && requestId > 0;
  const [request, setRequest] = useState<EquivalenceReviewRequest | null>(null);
  const [selectedReport, setSelectedReport] = useState<EquivalenceReport | null>(null);
  const [comment, setComment] = useState("");
  const [pendingDecision, setPendingDecision] = useState<"validé" | "refusé" | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const loading =
    authLoading ||
    Boolean(token && !authError && validRequestId && !request && !error);
  const pageError =
    error ||
    (!authLoading && authError) ||
    (!authLoading && !token && "Votre session n'est plus active. Reconnectez-vous.") ||
    (!authLoading && !validRequestId && "Identifiant de dossier invalide.");

  useEffect(() => {
    if (authLoading || authError || !token || !validRequestId) return;
    let active = true;
    getEquivalenceRequestForReview(requestId, token)
      .then((data) => {
        if (active) setRequest(data);
      })
      .catch((cause) => {
        if (!active) return;
        setErrorStatus(cause instanceof ApiError ? cause.status : null);
        setError(cause instanceof Error ? cause.message : "Impossible de charger le dossier.");
      });
    return () => {
      active = false;
    };
  }, [authError, authLoading, requestId, token, validRequestId]);

  async function openReport(reportId: number) {
    if (!token) return;
    setError("");
    try {
      setSelectedReport(await getEquivalenceReportForReview(reportId, token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible de charger le rapport.");
    }
  }

  async function confirmDecision() {
    if (!token || !selectedReport || !pendingDecision || !comment.trim()) return;
    setSaving(true);
    setError("");
    try {
      const updated = await decideEquivalenceReport(
        selectedReport.id,
        pendingDecision,
        comment.trim(),
        token,
      );
      setSelectedReport(updated);
      setRequest((current) =>
        current
          ? {
              ...current,
              reports: current.reports.map((report) =>
                report.id === updated.id ? updated : report,
              ),
            }
          : current,
      );
      setPendingDecision(null);
      setComment("");
      setNotice("La décision a été enregistrée et historisée.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible d'enregistrer la décision.");
    } finally {
      setSaving(false);
    }
  }

  function keepUnderReview() {
    setNotice("Le dossier reste à examiner. Aucune décision définitive n'a été enregistrée.");
    setPendingDecision(null);
  }

  return (
    <ResponsablePage
      title="Détail de la demande d'équivalence"
      subtitle="Les données affichées sont confidentielles et réservées au Responsable NAU."
    >
      <Link href="/responsable/equivalence" className="mb-5 inline-flex items-center gap-2 text-sm font-medium text-blue-600 hover:text-blue-800">
        <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Retour aux demandes
      </Link>

      {pageError && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
        >
          {pageError}
        </div>
      )}
      {notice && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{notice}</div>}

      {loading ? (
        <p className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Chargement du dossier…</p>
      ) : !request ? (
        <p role="status" className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
          {errorStatus === 404
            ? "Dossier introuvable."
            : errorStatus === 403
              ? "Accès refusé : ce dossier est réservé au Responsable NAU autorisé."
              : pageError || "Le dossier n'a pas pu être chargé."}
        </p>
      ) : (
        <div className="space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-blue-600">Dossier #{request.id}</p>
                <h2 className="mt-1 text-xl font-bold text-slate-900">{request.candidate_name}</h2>
                <p className="text-sm text-slate-500">{request.candidate_email}</p>
              </div>
              <span className="rounded-full bg-blue-50 px-3 py-1 text-sm font-medium text-blue-700">{request.status}</span>
            </div>
            <dl className="mt-5 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div><dt className="text-slate-500">Établissement</dt><dd className="mt-1 font-medium text-slate-900">{request.origin_institution}</dd></div>
              <div><dt className="text-slate-500">Pays</dt><dd className="mt-1 font-medium text-slate-900">{request.origin_country}</dd></div>
              <div><dt className="text-slate-500">Diplôme</dt><dd className="mt-1 font-medium text-slate-900">{request.origin_degree}</dd></div>
              <div><dt className="text-slate-500">Année d&apos;obtention</dt><dd className="mt-1 font-medium text-slate-900">{request.graduation_year ?? "Non renseignée"}</dd></div>
            </dl>
          </section>

          <section className="grid gap-5 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-4 flex items-center gap-2"><FileText className="h-5 w-5 text-blue-600" /><h2 className="font-semibold text-slate-900">Documents déposés</h2></div>
              {request.documents.length === 0 ? <p className="text-sm text-slate-500">Aucun document.</p> : <ul className="space-y-2">{request.documents.map((document) => <li key={document.id} className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-sm"><span className="font-medium text-slate-800">{document.original_filename}</span><span className="text-xs text-slate-500">{document.status}</span></li>)}</ul>}
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-4 flex items-center gap-2"><FileText className="h-5 w-5 text-violet-600" /><h2 className="font-semibold text-slate-900">Matières extraites ({request.courses.length})</h2></div>
              {request.courses.length === 0 ? <p className="text-sm text-slate-500">Aucune matière extraite.</p> : <div className="max-h-64 space-y-2 overflow-y-auto">{request.courses.map((course) => <div key={course.id} className="rounded-xl border border-slate-100 px-3 py-2"><p className="font-medium text-slate-800">{course.course_name || "Matière sans nom"}</p><p className="text-xs text-slate-500">{course.course_code || "Sans code"} · {course.correction_status}</p></div>)}</div>}
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center gap-2"><History className="h-5 w-5 text-amber-600" /><h2 className="font-semibold text-slate-900">Rapports et décision humaine</h2></div>
            {request.reports.length === 0 ? <p className="text-sm text-slate-500">Aucun rapport généré.</p> : <div className="space-y-3">{request.reports.map((report) => <div key={report.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 p-4"><div><p className="font-medium text-slate-900">{report.programme_name}</p><p className="text-sm text-slate-500">Taux de correspondance : {report.overall_score == null ? "Non disponible" : `${report.overall_score.toFixed(1)} %`}</p></div><div className="flex items-center gap-3"><span className={`rounded-full px-2.5 py-1 text-xs font-medium ${reportStatusClass(report.status)}`}>{reportStatusLabel(report.status)}</span><button type="button" onClick={() => void openReport(report.id)} className="text-sm font-medium text-blue-600 hover:text-blue-800">Ouvrir le rapport</button></div></div>)}</div>}
          </section>

          {selectedReport && (
            <section className="rounded-2xl border border-blue-200 bg-blue-50/40 p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold text-slate-900">{selectedReport.programme_name}</h2><p className="text-sm text-slate-600">Rapport #{selectedReport.id} · taux global {selectedReport.overall_score == null ? "non disponible" : `${selectedReport.overall_score.toFixed(1)} %`}</p></div><span className={`rounded-full px-3 py-1 text-sm font-medium ${reportStatusClass(selectedReport.status)}`}>{reportStatusLabel(selectedReport.status)}</span></div>
              <div className="mt-5 grid gap-3 sm:grid-cols-3"><div className="rounded-xl bg-white p-3"><p className="text-xs text-slate-500">Matières reconnues</p><p className="mt-1 text-xl font-bold text-emerald-700">{selectedReport.comparison.matched_count}</p></div><div className="rounded-xl bg-white p-3"><p className="text-xs text-slate-500">Correspondances partielles</p><p className="mt-1 text-xl font-bold text-amber-700">{selectedReport.comparison.partial_count}</p></div><div className="rounded-xl bg-white p-3"><p className="text-xs text-slate-500">Matières manquantes</p><p className="mt-1 text-xl font-bold text-red-700">{selectedReport.comparison.missing_count}</p></div></div>
              <div className="mt-5 grid gap-4 md:grid-cols-2">
                <div className="rounded-xl bg-white p-4"><h3 className="font-medium text-slate-900">Matières reconnues</h3><ul className="mt-2 space-y-1 text-sm text-slate-600">{selectedReport.comparison.comparisons.filter((item) => item.status === "matched").map((item) => <li key={item.official_course_id}>✓ {item.official_course_name}</li>)}</ul></div>
                <div className="rounded-xl bg-white p-4"><h3 className="font-medium text-slate-900">Matières manquantes</h3><ul className="mt-2 space-y-1 text-sm text-slate-600">{selectedReport.comparison.comparisons.filter((item) => item.status === "missing").map((item) => <li key={item.official_course_id}>• {item.official_course_name}</li>)}</ul></div>
              </div>
              <div className="mt-5 rounded-xl bg-white p-4"><h3 className="font-medium text-slate-900">Historique des décisions</h3>{selectedReport.decision_history.length === 0 ? <p className="mt-2 text-sm text-slate-500">Aucune décision enregistrée.</p> : <ul className="mt-3 space-y-3">{selectedReport.decision_history.map((decision) => <li key={decision.id} className="border-l-2 border-blue-200 pl-3 text-sm"><p className="font-medium text-slate-800">{reportStatusLabel(decision.decision)} · {decision.reviewer_name}</p><p className="text-xs text-slate-500">{new Date(decision.created_at).toLocaleString("fr-FR")}</p>{decision.comment && <p className="mt-1 text-slate-600">{decision.comment}</p>}</li>)}</ul>}</div>
              <div className="mt-5 flex flex-wrap gap-3"><button type="button" onClick={keepUnderReview} className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Laisser à examiner</button><button type="button" onClick={() => setPendingDecision("validé")} className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"><CheckCircle2 className="h-4 w-4" /> Valider</button><button type="button" onClick={() => setPendingDecision("refusé")} className="inline-flex items-center gap-2 rounded-xl bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"><XCircle className="h-4 w-4" /> Refuser</button></div>
              {pendingDecision && <div className="mt-4 rounded-xl border border-slate-200 bg-white p-4"><p className="font-medium text-slate-900">Confirmer la décision « {reportStatusLabel(pendingDecision)} »</p><p className="mt-1 text-sm text-slate-500">Un commentaire est requis pour historiser la décision.</p><textarea value={comment} onChange={(event) => setComment(event.target.value)} rows={3} placeholder="Justification de la décision" className="mt-3 w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100" /><div className="mt-3 flex justify-end gap-2"><button type="button" onClick={() => setPendingDecision(null)} className="rounded-xl px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">Annuler</button><button type="button" disabled={saving || !comment.trim()} onClick={() => void confirmDecision()} className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">{saving ? "Enregistrement…" : "Confirmer"}</button></div></div>}
            </section>
          )}
        </div>
      )}
    </ResponsablePage>
  );
}

export default function ResponsableEquivalenceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-label="Chargement du dossier d'équivalence"
          className="min-h-[50vh] px-4 py-6 sm:px-6"
        >
          <span className="sr-only">Chargement du dossier d&apos;équivalence…</span>
          <div aria-hidden="true" className="mx-auto max-w-6xl animate-pulse space-y-4">
            <div className="h-7 w-48 rounded-lg bg-slate-200" />
            <div className="h-32 rounded-2xl border border-slate-200 bg-white" />
          </div>
        </div>
      }
    >
      <ResponsableEquivalenceDetailContent params={params} />
    </Suspense>
  );
}
