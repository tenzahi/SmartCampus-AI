"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Pencil, Plus, Tag, Trash2, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import {
  createTarif,
  deleteTarif,
  Formation,
  listAllTarifs,
  listFormations,
  listProgrammesPedagogiques,
  ProgrammePedagogique,
  Tarif,
  TarifPayload,
  updateTarif,
} from "@/lib/api";

const emptyForm = {
  programme_id: "",
  type_frais: "",
  montant: "",
  devise: "TND",
  annee_academique: "",
  modalite_paiement: "",
  statut_publication: "publie",
  date_debut_validite: "",
  date_fin_validite: "",
  description: "",
};

const statuts: Record<string, { label: string; variant: "success" | "warning" | "neutral" }> = {
  publie: { label: "Publié", variant: "success" },
  brouillon: { label: "Brouillon", variant: "warning" },
  archive: { label: "Archivé", variant: "neutral" },
};

const inputClass =
  "mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-100";
const labelClass = "text-xs font-medium text-slate-700";

function messageOf(cause: unknown, fallback: string) {
  return cause instanceof Error ? cause.message : fallback;
}

function formatDay(value: string) {
  return value.split("-").reverse().join("/");
}

function formatValidity(item: Tarif) {
  const { date_debut_validite: debut, date_fin_validite: fin } = item;
  if (debut && fin) return `Du ${formatDay(debut)} au ${formatDay(fin)}`;
  if (debut) return `À partir du ${formatDay(debut)}`;
  if (fin) return `Jusqu'au ${formatDay(fin)}`;
  return "Sans limite";
}

export default function ResponsableTarifsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Tarif[]>([]);
  const [formations, setFormations] = useState<Formation[]>([]);
  const [programmes, setProgrammes] = useState<ProgrammePedagogique[]>([]);
  const [form, setForm] = useState(emptyForm);
  const [editing, setEditing] = useState<Tarif | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const [tarifData, formationData, programmeData] = await Promise.all([
        listAllTarifs(token),
        listFormations(token),
        listProgrammesPedagogiques(token),
      ]);
      setItems(tarifData);
      setFormations(formationData);
      setProgrammes(programmeData);
    } catch (cause) {
      setError(messageOf(cause, "Impossible de charger les tarifs."));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const formationById = useMemo(
    () => new Map(formations.map((item) => [item.id, item])),
    [formations],
  );
  const programmeById = useMemo(
    () => new Map(programmes.map((item) => [item.id, item])),
    [programmes],
  );

  // Un tarif dépend soit d'une formation, soit d'un programme pédagogique.
  // Dans le second cas, le rattachement est conservé tel quel à la modification.
  const lockedParent = editing !== null && editing.programme_pedagogique_id !== null;

  function parentName(item: Tarif) {
    if (item.programme_id !== null) {
      const formation = formationById.get(item.programme_id);
      return formation ? `${formation.nom} (${formation.etablissement})` : `Formation #${item.programme_id}`;
    }
    const programme = programmeById.get(item.programme_pedagogique_id ?? 0);
    return programme?.nom ?? `Programme #${item.programme_pedagogique_id}`;
  }

  function update(field: keyof typeof emptyForm, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  function reset() {
    setEditing(null);
    setForm(emptyForm);
  }

  function edit(item: Tarif) {
    setEditing(item);
    setError("");
    setSuccess("");
    setForm({
      programme_id: item.programme_id === null ? "" : String(item.programme_id),
      type_frais: item.type_frais,
      montant: String(item.montant),
      devise: item.devise,
      annee_academique: item.annee_academique ?? "",
      modalite_paiement: item.modalite_paiement ?? "",
      statut_publication: item.statut_publication,
      date_debut_validite: item.date_debut_validite ?? "",
      date_fin_validite: item.date_fin_validite ?? "",
      description: item.description ?? "",
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    setSaving(true);
    setError("");
    setSuccess("");
    const payload: TarifPayload = {
      ...(lockedParent ? {} : { programme_id: Number(form.programme_id) }),
      type_frais: form.type_frais,
      montant: Number(form.montant),
      devise: form.devise,
      annee_academique: form.annee_academique,
      modalite_paiement: form.modalite_paiement || null,
      statut_publication: form.statut_publication,
      date_debut_validite: form.date_debut_validite || null,
      date_fin_validite: form.date_fin_validite || null,
      description: form.description || null,
    };
    try {
      if (editing === null) await createTarif(payload, token);
      else await updateTarif(editing.id, payload, token);
      reset();
      setSuccess("Le tarif a été enregistré.");
      await load();
    } catch (cause) {
      setError(messageOf(cause, "Impossible d'enregistrer le tarif."));
    } finally {
      setSaving(false);
    }
  }

  async function remove(item: Tarif) {
    if (!token || !window.confirm(`Supprimer le tarif « ${item.type_frais} » de ${parentName(item)} ?`)) return;
    setError("");
    setSuccess("");
    try {
      await deleteTarif(item.id, token);
      if (editing?.id === item.id) reset();
      setSuccess("Le tarif a été supprimé.");
      await load();
    } catch (cause) {
      setError(messageOf(cause, "Impossible de supprimer le tarif."));
    }
  }

  return (
    <ResponsablePage
      title="Tarifs"
      subtitle="Gérez les tarifs des formations. Seuls les tarifs publiés et valides sont visibles par les candidats."
    >
      {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}

      <div className="mb-6">
        <SectionCard title={editing === null ? "Ajouter un tarif" : "Modifier le tarif"}>
          <form onSubmit={submit} className="grid gap-4 md:grid-cols-4">
            <label className={`${labelClass} md:col-span-2`}>
              Formation
              <select required={!lockedParent} disabled={lockedParent} value={form.programme_id} onChange={(event) => update("programme_id", event.target.value)} className={inputClass}>
                <option value="">{lockedParent && editing ? parentName(editing) : "Sélectionner une formation"}</option>
                {formations.map((item) => <option key={item.id} value={item.id}>{item.nom} ({item.etablissement})</option>)}
              </select>
            </label>
            <label className={labelClass}>
              Type de frais
              <input required maxLength={50} value={form.type_frais} onChange={(event) => update("type_frais", event.target.value)} placeholder="scolarite" className={inputClass} />
            </label>
            <label className={labelClass}>
              Année académique
              <input required pattern="[0-9]{4}-[0-9]{4}" title="Format attendu : 2026-2027" value={form.annee_academique} onChange={(event) => update("annee_academique", event.target.value)} placeholder="2026-2027" className={inputClass} />
            </label>
            <label className={labelClass}>
              Montant
              <input required type="number" min="0" step="0.01" value={form.montant} onChange={(event) => update("montant", event.target.value)} className={inputClass} />
            </label>
            <label className={labelClass}>
              Devise
              <select value={form.devise} onChange={(event) => update("devise", event.target.value)} className={inputClass}>
                <option value="TND">TND</option>
                <option value="EUR">EUR</option>
                <option value="USD">USD</option>
              </select>
            </label>
            <label className={labelClass}>
              Modalité de paiement
              <input maxLength={100} value={form.modalite_paiement} onChange={(event) => update("modalite_paiement", event.target.value)} className={inputClass} />
            </label>
            <label className={labelClass}>
              Publication
              <select value={form.statut_publication} onChange={(event) => update("statut_publication", event.target.value)} className={inputClass}>
                {Object.entries(statuts).map(([value, { label }]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className={`${labelClass} md:col-span-2`}>
              Début de validité
              <input type="date" value={form.date_debut_validite} onChange={(event) => update("date_debut_validite", event.target.value)} className={inputClass} />
            </label>
            <label className={`${labelClass} md:col-span-2`}>
              Fin de validité
              <input type="date" min={form.date_debut_validite || undefined} value={form.date_fin_validite} onChange={(event) => update("date_fin_validite", event.target.value)} className={inputClass} />
            </label>
            <label className={`${labelClass} md:col-span-4`}>
              Description
              <textarea rows={2} value={form.description} onChange={(event) => update("description", event.target.value)} className={inputClass} />
            </label>
            <div className="flex gap-2 md:col-span-4">
              <button disabled={saving} className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50">
                <Plus className="h-4 w-4" />
                {editing === null ? "Ajouter" : "Enregistrer"}
              </button>
              {editing !== null && (
                <button type="button" onClick={reset} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2 text-sm text-slate-700 transition hover:bg-slate-50">
                  <X className="h-4 w-4" />
                  Annuler
                </button>
              )}
            </div>
          </form>
        </SectionCard>
      </div>

      <SectionCard title={`Grille tarifaire (${items.length})`}>
        {loading ? (
          <p className="text-sm text-slate-500">Chargement…</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">Aucun tarif enregistré.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pr-4">Type</th>
                  <th className="py-3 pr-4">Formation</th>
                  <th className="py-3 pr-4">Montant</th>
                  <th className="py-3 pr-4">Année</th>
                  <th className="py-3 pr-4">Validité</th>
                  <th className="py-3 pr-4">Publication</th>
                  <th className="py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => {
                  const statut = statuts[item.statut_publication] ?? { label: item.statut_publication, variant: "neutral" as const };
                  return (
                    <tr key={item.id} className="transition-colors hover:bg-slate-50/70">
                      <td className="py-3.5 pr-4">
                        <div className="flex items-center gap-2 font-medium text-[#172033]">
                          <Tag className="h-4 w-4 text-indigo-600" />
                          {item.type_frais}
                        </div>
                        <p className="mt-0.5 text-xs text-slate-500">{item.description || "Sans description"}</p>
                      </td>
                      <td className="py-3.5 pr-4 text-slate-700">{parentName(item)}</td>
                      <td className="py-3.5 pr-4 text-slate-700">
                        {item.montant.toLocaleString("fr-FR")} {item.devise}
                        {item.modalite_paiement && <p className="text-xs text-slate-500">{item.modalite_paiement}</p>}
                      </td>
                      <td className="py-3.5 pr-4 text-slate-700">{item.annee_academique || "—"}</td>
                      <td className="py-3.5 pr-4 text-xs text-slate-600">{formatValidity(item)}</td>
                      <td className="py-3.5 pr-4"><StatusBadge variant={statut.variant}>{statut.label}</StatusBadge></td>
                      <td className="py-3.5">
                        <button type="button" onClick={() => edit(item)} className="mr-3 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"><Pencil className="h-3.5 w-3.5" /> Modifier</button>
                        <button type="button" onClick={() => void remove(item)} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><Trash2 className="h-3.5 w-3.5" /> Supprimer</button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </ResponsablePage>
  );
}
