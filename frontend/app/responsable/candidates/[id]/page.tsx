"use client";

import Link from "next/link";
import { ArrowLeft, FileText } from "lucide-react";
import { Suspense, use, useEffect, useState } from "react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";
import { ApiError, getPreinscriptionForReview, PreinscriptionReviewDetail } from "@/lib/api";

const statusLabels: Record<PreinscriptionReviewDetail["status"], string> = {
  draft: "Brouillon",
  submitted: "Soumise",
  under_review: "À examiner",
  accepted: "Acceptée",
  rejected: "Refusée",
};

function formatDate(value: string | null) {
  if (!value) return "Non renseignée";
  return new Date(value).toLocaleString("fr-FR");
}

function display(value: string | number | null | undefined) {
  return value === null || value === undefined || value === "" ? "Non renseigné" : String(value);
}

function ResponsableCandidateDetailContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { token } = useAuth();
  const [dossier, setDossier] = useState<PreinscriptionReviewDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [error, setError] = useState("");
  const candidateId = Number(id);

  useEffect(() => {
    if (!token) return;
    if (!Number.isInteger(candidateId) || candidateId < 1) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLoading(false);
      setError("Identifiant de dossier invalide.");
      return;
    }
    let active = true;
    // Reset the request state before synchronizing with the API resource.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    setError("");
    setErrorStatus(null);
    getPreinscriptionForReview(candidateId, token)
      .then((data) => {
        if (active) setDossier(data);
      })
      .catch((cause) => {
        if (!active) return;
        setDossier(null);
        setErrorStatus(cause instanceof ApiError ? cause.status : null);
        setError(cause instanceof Error ? cause.message : "Impossible de charger le dossier.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [candidateId, token]);

  const fullName = dossier ? [dossier.first_name, dossier.last_name].filter(Boolean).join(" ") || `Candidat #${dossier.user_id}` : "Dossier du candidat";

  return (
    <ResponsablePage title="Dossier du candidat" subtitle="Consultation réservée au Responsable NAU autorisé.">
      <Link href="/responsable/candidates" className="mb-5 inline-flex items-center gap-2 text-sm font-medium text-indigo-700 hover:text-indigo-900"><ArrowLeft className="h-4 w-4" aria-hidden="true" />Retour aux candidats</Link>

      {loading && <div role="status" className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Chargement du dossier…</div>}

      {!loading && errorStatus === 403 && <div role="alert" className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-800">Accès refusé : ce dossier est réservé au Responsable NAU autorisé.</div>}
      {!loading && errorStatus === 404 && <div role="alert" className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">Dossier introuvable.</div>}
      {!loading && errorStatus !== 403 && errorStatus !== 404 && error && <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">{error}</div>}

      {!loading && dossier && <div className="space-y-5">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Préinscription #{dossier.id}</p><h2 className="mt-1 text-xl font-bold text-slate-900">{fullName}</h2><p className="text-sm text-slate-500">{display(dossier.email)}</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-medium text-indigo-700">{statusLabels[dossier.status]}</span></div>
          <dl className="mt-5 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4"><div><dt className="text-slate-500">Téléphone</dt><dd className="mt-1 font-medium text-slate-900">{display(dossier.phone)}</dd></div><div><dt className="text-slate-500">Nationalité</dt><dd className="mt-1 font-medium text-slate-900">{display(dossier.nationality)}</dd></div><div><dt className="text-slate-500">Identifiant candidat</dt><dd className="mt-1 font-medium text-slate-900">{dossier.user_id}</dd></div><div><dt className="text-slate-500">Niveau d’études</dt><dd className="mt-1 font-medium text-slate-900">{display(dossier.education_level)}</dd></div></dl>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><h2 className="font-semibold text-slate-900">Informations académiques</h2><dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2"><div><dt className="text-slate-500">Formation</dt><dd className="mt-1 font-medium text-slate-900">{dossier.formation ? `${dossier.formation.nom} (${dossier.formation.id})` : `Formation #${dossier.programme_id} — libellé indisponible`}</dd></div><div><dt className="text-slate-500">Spécialité</dt><dd className="mt-1 font-medium text-slate-900">{dossier.specialite ? `${dossier.specialite.nom} (${dossier.specialite.code})` : dossier.specialite_id ? `Spécialité #${dossier.specialite_id} — libellé indisponible` : "Aucune spécialité renseignée"}</dd></div><div><dt className="text-slate-500">Année académique</dt><dd className="mt-1 font-medium text-slate-900">{dossier.academic_year}</dd></div><div><dt className="text-slate-500">Établissement d’origine</dt><dd className="mt-1 font-medium text-slate-900">{display(dossier.origin_institution)}</dd></div></dl><div className="mt-5"><h3 className="text-sm font-medium text-slate-700">Motivation</h3><p className="mt-2 whitespace-pre-wrap rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{display(dossier.motivation)}</p></div></section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><h2 className="font-semibold text-slate-900">Informations de suivi</h2><dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4"><div><dt className="text-slate-500">Créé le</dt><dd className="mt-1 font-medium text-slate-900">{formatDate(dossier.created_at)}</dd></div><div><dt className="text-slate-500">Soumis le</dt><dd className="mt-1 font-medium text-slate-900">{formatDate(dossier.submitted_at)}</dd></div><div><dt className="text-slate-500">Dernière modification</dt><dd className="mt-1 font-medium text-slate-900">{formatDate(dossier.updated_at)}</dd></div><div><dt className="text-slate-500">Décidé le</dt><dd className="mt-1 font-medium text-slate-900">{formatDate(dossier.reviewed_at)}</dd></div></dl>{dossier.decision_comment && <div className="mt-5"><h3 className="text-sm font-medium text-slate-700">Commentaire de décision</h3><p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{dossier.decision_comment}</p></div>}</section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><div className="flex items-center gap-2"><FileText className="h-5 w-5 text-indigo-600" /><h2 className="font-semibold text-slate-900">Documents et diplômes</h2></div><p className="mt-3 text-sm text-slate-600">{dossier.documents_available ? "Des documents sont disponibles via un accès sécurisé." : dossier.documents_unavailable_reason}</p></section>
      </div>}
    </ResponsablePage>
  );
}

export default function ResponsableCandidateDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <ResponsablePage
          title="Dossier du candidat"
          subtitle="Consultation réservée au Responsable NAU autorisé."
        >
          <div
            role="status"
            className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500"
          >
            Chargement du dossier…
          </div>
        </ResponsablePage>
      }
    >
      <ResponsableCandidateDetailContent params={params} />
    </Suspense>
  );
}
