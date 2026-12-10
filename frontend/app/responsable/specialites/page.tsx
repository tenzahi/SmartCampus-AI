"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Layers, Pencil, Plus, Trash2, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import { createSpecialite, deleteSpecialite, Formation, listFormations, listSpecialites, Specialite, updateSpecialite } from "@/lib/api";

const emptyForm = { programme_id: "", nom: "", code: "", description: "" };

export default function ResponsableSpecialitesPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Specialite[]>([]);
  const [formations, setFormations] = useState<Formation[]>([]);
  const [form, setForm] = useState(emptyForm);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try { const [specialites, formationData] = await Promise.all([listSpecialites(undefined, token), listFormations(token)]); setItems(specialites); setFormations(formationData); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de charger les spécialités."); } finally { setLoading(false); }
  }, [token]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);
  function edit(item: Specialite) { setEditingId(item.id); setForm({ programme_id: String(item.programme_id), nom: item.nom, code: item.code, description: item.description || "" }); }
  function reset() { setEditingId(null); setForm(emptyForm); }
  async function submit(event: FormEvent) { event.preventDefault(); if (!token) return; setSaving(true); setError(""); setSuccess(""); try { const payload = { programme_id: Number(form.programme_id), nom: form.nom, code: form.code, description: form.description || null }; if (editingId === null) await createSpecialite(payload, token); else await updateSpecialite(editingId, payload, token); reset(); setSuccess("La spécialité a été enregistrée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible d’enregistrer la spécialité."); } finally { setSaving(false); } }
  async function remove(item: Specialite) { if (!token || !window.confirm(`Supprimer la spécialité « ${item.nom} » ?`)) return; try { await deleteSpecialite(item.id, token); setSuccess("La spécialité a été supprimée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de supprimer la spécialité."); } }

  return <ResponsablePage title="Spécialités" subtitle="Ajoutez et mettez à jour les spécialités du catalogue officiel.">
    {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}{success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}
    <div className="mb-6">
      <SectionCard title={editingId === null ? "Ajouter une spécialité" : "Modifier la spécialité"}>
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-4">
          <label className="text-xs font-medium text-slate-700">
            Formation
            <select required value={form.programme_id} onChange={(e) => setForm({ ...form, programme_id: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20">
              <option value="">Sélectionner</option>
              {formations.map((item) => <option key={item.id} value={item.id}>{item.nom}</option>)}
            </select>
          </label>
          <label className="text-xs font-medium text-slate-700">
            Nom
            <input required value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Code
            <input required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Description
            <input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
          </label>
          <div className="flex gap-2 md:col-span-4">
            <button disabled={saving || !form.programme_id} className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"><Plus className="h-4 w-4" />{editingId === null ? "Ajouter" : "Enregistrer"}</button>
            {editingId !== null && <button type="button" onClick={reset} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2 text-sm text-slate-700 transition hover:bg-slate-50"><X className="h-4 w-4" />Annuler</button>}
          </div>
        </form>
      </SectionCard>
    </div>
    <SectionCard title={`Spécialités (${items.length})`}>
      {loading ? <p className="text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="text-sm text-slate-500">Aucune spécialité disponible.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Spécialité</th><th className="py-3 pr-4">Formation</th><th className="py-3 pr-4">État</th><th className="py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id} className="transition-colors hover:bg-slate-50/70"><td className="py-3.5 pr-4"><div className="flex items-center gap-2 font-medium text-[#172033]"><Layers className="h-4 w-4 text-indigo-600" />{item.nom}</div><p className="text-xs text-slate-500">{item.code}</p></td><td className="py-3.5 pr-4 text-slate-600">{formations.find((formation) => formation.id === item.programme_id)?.nom || `Formation #${item.programme_id}`}</td><td className="py-3.5 pr-4"><StatusBadge variant={item.actif ? "success" : "neutral"}>{item.actif ? "Active" : "Inactive"}</StatusBadge></td><td className="py-3.5"><button type="button" onClick={() => edit(item)} className="mr-3 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"><Pencil className="h-3.5 w-3.5" /> Modifier</button><button type="button" onClick={() => void remove(item)} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><Trash2 className="h-3.5 w-3.5" /> Supprimer</button></td></tr>)}</tbody></table></div>}
    </SectionCard>
  </ResponsablePage>;
}
