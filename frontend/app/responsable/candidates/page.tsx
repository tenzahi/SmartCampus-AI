"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, CheckCircle2, Clock, Eye, FileText, Search, Users, X, XCircle } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { StatCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import {
  decidePreinscription,
  Formation,
  listFormations,
  listAllPreinscriptionsForReview,
  listSpecialites,
  Preinscription,
  PreinscriptionDecision,
  PreinscriptionStatus,
  Specialite,
} from "@/lib/api";

const statusLabels: Record<PreinscriptionStatus, string> = {
  draft: "Brouillon",
  submitted: "Soumise",
  under_review: "À examiner",
  accepted: "Acceptée",
  rejected: "Refusée",
};

function candidateName(item: Preinscription) {
  return [item.first_name, item.last_name].filter(Boolean).join(" ") || `Candidat #${item.user_id}`;
}

export default function ResponsableCandidatesPage() {
  const { token } = useAuth();
  const router = useRouter();
  const [items, setItems] = useState<Preinscription[]>([]);
  const [formations, setFormations] = useState<Formation[]>([]);
  const [specialites, setSpecialites] = useState<Specialite[]>([]);
  const [status, setStatus] = useState<PreinscriptionStatus | "">("submitted");
  const [formationId, setFormationId] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Preinscription | null>(null);
  const [decision, setDecision] = useState<PreinscriptionDecision | null>(null);
  const [comment, setComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [preinscriptions, formationData, specialiteData] = await Promise.all([
        listAllPreinscriptionsForReview(token),
        listFormations(token),
        listSpecialites(undefined, token),
      ]);
      setItems(preinscriptions);
      setFormations(formationData);
      setSpecialites(specialiteData);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible de charger les demandes de préinscription.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    // The loader synchronizes the component with the authenticated API resource.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadData();
  }, [loadData]);

  const formationById = useMemo(() => new Map(formations.map((item) => [item.id, item])), [formations]);
  const specialiteById = useMemo(() => new Map(specialites.map((item) => [item.id, item])), [specialites]);

  const counts = useMemo(() => {
    const result = { submitted: 0, under_review: 0, accepted: 0, rejected: 0, draft: 0 };
    for (const item of items) result[item.status] += 1;
    return result;
  }, [items]);

  const visibleItems = useMemo(() => {
    const terme = search.trim().toLowerCase();
    return items.filter(
      (item) =>
        (!status || item.status === status) &&
        (!formationId || item.programme_id === Number(formationId)) &&
        (!terme || `${candidateName(item)} ${item.email ?? ""} #${item.id}`.toLowerCase().includes(terme)),
    );
  }, [formationId, items, search, status]);

  async function saveDecision() {
    if (!token || !selected || !decision) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      await decidePreinscription(selected.id, decision, comment.trim() || null, token);
      setSelected(null);
      setDecision(null);
      setComment("");
      setSuccess("La décision a été enregistrée.");
      await loadData();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible d’enregistrer la décision.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ResponsablePage title="Dossiers des candidats" subtitle="Consultez et traitez les demandes de préinscription autorisées.">
      <section aria-label="Suivi des dossiers" className="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Dossiers soumis" value={loading ? "—" : counts.submitted} icon={<FileText className="h-6 w-6" />} accent="indigo" />
        <StatCard label="En cours d'examen" value={loading ? "—" : counts.under_review} icon={<Clock className="h-6 w-6" />} accent="amber" />
        <StatCard label="Dossiers acceptés" value={loading ? "—" : counts.accepted} icon={<CheckCircle2 className="h-6 w-6" />} accent="emerald" />
        <StatCard label="Dossiers refusés" value={loading ? "—" : counts.rejected} icon={<XCircle className="h-6 w-6" />} accent="slate" />
      </section>

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <Users className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-semibold text-[#172033]">Préinscriptions</h2>
            <p className="text-xs text-slate-500">{visibleItems.length} dossier(s) affiché(s) sur {items.length}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
        <label className="relative">
          <span className="sr-only">Rechercher un candidat</span>
          <Search aria-hidden="true" className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Nom, e-mail ou n° de dossier" className="w-64 max-w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none" />
        </label>
        <label className="text-sm font-medium text-slate-600">
          <span className="mr-2">Formation</span>
          <select value={formationId} onChange={(event) => setFormationId(event.target.value)} className="max-w-56 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none">
            <option value="">Toutes</option>
            {formations.map((item) => <option key={item.id} value={item.id}>{item.nom} ({item.etablissement})</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-600">
          <span className="mr-2">Statut</span>
          <select value={status} onChange={(event) => setStatus(event.target.value as PreinscriptionStatus | "")} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none">
            <option value="submitted">Soumises</option>
            <option value="under_review">À examiner</option>
            <option value="accepted">Acceptées</option>
            <option value="rejected">Refusées</option>
            <option value="">Tous les statuts</option>
          </select>
        </label>
        </div>
      </div>

      {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading ? <p className="px-5 py-8 text-sm text-slate-500">Chargement des demandes…</p> : visibleItems.length === 0 ? <p className="px-5 py-8 text-sm text-slate-500">Aucune demande ne correspond à ces critères.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-5 py-3">Candidat</th><th className="px-5 py-3">Formation choisie</th><th className="px-5 py-3">Année</th><th className="px-5 py-3">Statut</th><th className="px-5 py-3"><span className="sr-only">Action</span></th></tr></thead><tbody className="divide-y divide-slate-100">{visibleItems.map((item) => { const formation = formationById.get(item.programme_id); const specialite = item.specialite_id ? specialiteById.get(item.specialite_id) : null; const canDecide = item.status === "submitted" || item.status === "under_review"; const openDetails = () => router.push(`/responsable/candidates/${item.id}`); return <tr key={item.id} tabIndex={0} onClick={openDetails} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openDetails(); } }} className="cursor-pointer align-top hover:bg-slate-50 focus:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-indigo-500"><td className="px-5 py-4"><Link href={`/responsable/candidates/${item.id}`} onClick={(event) => event.stopPropagation()} className="font-medium text-indigo-700 hover:text-indigo-900 hover:underline">{candidateName(item)}</Link><p className="text-xs text-slate-500">{item.email || "E-mail non renseigné"}</p><p className="text-xs text-slate-500">Dossier #{item.id}</p></td><td className="px-5 py-4 text-slate-700"><p>{formation?.nom || `Formation #${item.programme_id}`}</p>{specialite && <p className="text-xs text-slate-500">{specialite.nom} ({specialite.code})</p>}</td><td className="px-5 py-4 text-slate-700">{item.academic_year}</td><td className="px-5 py-4"><StatusBadge variant={item.status === "accepted" ? "success" : item.status === "rejected" ? "danger" : item.status === "under_review" ? "warning" : "info"}>{statusLabels[item.status]}</StatusBadge></td><td className="px-5 py-4 text-right"><div className="flex flex-wrap justify-end gap-2"><Link href={`/responsable/candidates/${item.id}`} onClick={(event) => event.stopPropagation()} className="inline-flex items-center gap-1 text-xs font-medium text-indigo-700 hover:text-indigo-900"><Eye className="h-3.5 w-3.5" />Consulter</Link>{canDecide ? <><button type="button" onClick={(event) => { event.stopPropagation(); setSelected(item); setDecision("accepted"); }} className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700"><Check className="h-3.5 w-3.5" />Accepter</button><button type="button" onClick={(event) => { event.stopPropagation(); setSelected(item); setDecision("rejected"); }} className="inline-flex items-center gap-1 text-xs font-medium text-rose-700"><X className="h-3.5 w-3.5" />Refuser</button></> : <span className="text-xs text-slate-400">Décision enregistrée</span>}</div></td></tr>; })}</tbody></table></div>}
      </div>

      {selected && decision && <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><h2 className="font-semibold text-slate-900">Confirmer la décision pour {candidateName(selected)}</h2><p className="mt-1 text-sm text-slate-500">Décision : {decision === "accepted" ? "Acceptée" : "Refusée"}</p><textarea value={comment} onChange={(event) => setComment(event.target.value)} rows={3} placeholder="Commentaire facultatif" className="mt-4 w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100" /><div className="mt-3 flex justify-end gap-2"><button type="button" onClick={() => { setSelected(null); setDecision(null); }} className="rounded-xl px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">Annuler</button><button type="button" disabled={saving} onClick={() => void saveDecision()} className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{saving ? "Enregistrement…" : "Confirmer"}</button></div></div>}
    </ResponsablePage>
  );
}
