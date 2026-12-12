"use client";

import Link from "next/link";
import { Search, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import ResponsablePage from "@/components/ResponsablePage";
import { StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import {
  EquivalenceReviewRequestSummary,
  listEquivalenceRequestsForReview,
} from "@/lib/api";

const statusOptions = [
  { value: "", label: "Tous les statuts" },
  { value: "draft", label: "Brouillon" },
  { value: "processing", label: "En traitement" },
  { value: "review_required", label: "À examiner" },
  { value: "submitted", label: "Soumis" },
  { value: "completed", label: "Terminé" },
  { value: "cancelled", label: "Annulé" },
];

function statusLabel(status: string) {
  return statusOptions.find((option) => option.value === status)?.label ?? status;
}

export default function ResponsableEquivalencePage() {
  const { token } = useAuth();
  const [requests, setRequests] = useState<EquivalenceReviewRequestSummary[]>([]);
  const [status, setStatus] = useState("");
  const [candidateSearch, setCandidateSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    let active = true;
    listEquivalenceRequestsForReview(token, { status, candidateSearch })
      .then((data) => {
        if (active) setRequests(data);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Impossible de charger les demandes d'équivalence.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, status, candidateSearch]);

  return (
    <ResponsablePage
      title="Demandes d'équivalence"
      subtitle="Examinez les dossiers candidats et préparez la décision humaine."
    >
      <div className="mb-5 grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:grid-cols-[1fr_220px]">
        <label className="relative block">
          <span className="sr-only">Rechercher un candidat</span>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={candidateSearch}
            onChange={(event) => setCandidateSearch(event.target.value)}
            placeholder="Rechercher par nom ou adresse e-mail"
            className="w-full rounded-xl border border-slate-200 py-2.5 pl-9 pr-3 text-sm text-[#172033] outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
        </label>
        <label>
          <span className="sr-only">Filtrer par statut</span>
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-[#172033] outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          >
            {statusOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="font-semibold text-slate-900">Dossiers candidats</h2>
            <p className="mt-1 text-xs text-slate-500">{requests.length} dossier(s) dans le résultat</p>
          </div>
          <ShieldCheck className="h-5 w-5 text-blue-600" aria-hidden="true" />
        </div>
        {loading ? (
          <p className="px-5 py-8 text-sm text-slate-500">Chargement des demandes…</p>
        ) : requests.length === 0 ? (
          <p className="px-5 py-8 text-sm text-slate-500">Aucun dossier ne correspond aux filtres.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Candidat</th>
                  <th className="px-5 py-3">Formation d&apos;origine</th>
                  <th className="px-5 py-3">Statut</th>
                  <th className="px-5 py-3">Rapports</th>
                  <th className="px-5 py-3"><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {requests.map((request) => (
                  <tr key={request.id} className="hover:bg-slate-50">
                    <td className="px-5 py-4">
                      <p className="font-medium text-slate-900">{request.candidate_name}</p>
                      <p className="text-xs text-slate-500">{request.candidate_email}</p>
                    </td>
                    <td className="px-5 py-4 text-slate-700">
                      {request.origin_degree} · {request.origin_institution}
                    </td>
                    <td className="px-5 py-4">
                      <StatusBadge variant={request.status === "completed" ? "success" : request.status === "cancelled" ? "danger" : request.status === "review_required" ? "warning" : "info"}>
                        {statusLabel(request.status)}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-4 text-slate-700">{request.report_count}</td>
                    <td className="px-5 py-4 text-right">
                      <Link
                        href={`/responsable/equivalence/${request.id}`}
                        className="inline-flex items-center rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
                      >
                        Consulter
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </ResponsablePage>
  );
}
