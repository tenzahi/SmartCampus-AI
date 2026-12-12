"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { FileCheck, Plus, Trash2 } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import { ConditionAdmission, createConditionAdmission, deleteConditionAdmission, Formation, listConditionsAdmission, listFormations } from "@/lib/api";

export default function ResponsableConditionsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<ConditionAdmission[]>([]);
  const [formations, setFormations] = useState<Formation[]>([]);
  const [form, setForm] = useState({ programme_id: "", type_condition: "", description: "", valeur: "", obligatoire: true });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const load = useCallback(async () => { if (!token) return; setLoading(true); try { const [conditions, formationData] = await Promise.all([listConditionsAdmission(token), listFormations(token)]); setItems(conditions); setFormations(formationData); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de charger les conditions d’admission."); } finally { setLoading(false); } }, [token]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);
  async function submit(event: FormEvent) { event.preventDefault(); if (!token) return; setSaving(true); setError(""); setSuccess(""); try { await createConditionAdmission({ programme_id: Number(form.programme_id), type_condition: form.type_condition, description: form.description, valeur: form.valeur || null, obligatoire: form.obligatoire, actif: true, statut_publication: "publie" }, token); setForm({ programme_id: "", type_condition: "", description: "", valeur: "", obligatoire: true }); setSuccess("La condition a été enregistrée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible d’enregistrer la condition."); } finally { setSaving(false); } }
  async function remove(item: ConditionAdmission) { if (!token || !window.confirm("Supprimer cette condition d’admission ?")) return; try { await deleteConditionAdmission(item.id, token); setSuccess("La condition a été supprimée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de supprimer la condition."); } }
  return <ResponsablePage title="Conditions d’admission" subtitle="Gérez les conditions rattachées aux formations du catalogue.">{error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}{success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}
    <div className="mb-6">
      <SectionCard title="Ajouter une condition d'admission">
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-4">
          <label className="text-xs font-medium text-slate-700">Formation<select required value={form.programme_id} onChange={(e) => setForm({ ...form, programme_id: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"><option value="">Sélectionner</option>{formations.map((item) => <option key={item.id} value={item.id}>{item.nom}</option>)}</select></label>
          <label className="text-xs font-medium text-slate-700">Type<input required value={form.type_condition} onChange={(e) => setForm({ ...form, type_condition: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label>
          <label className="text-xs font-medium text-slate-700">Valeur<input value={form.valeur} onChange={(e) => setForm({ ...form, valeur: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label>
          <label className="flex items-center gap-2 pt-6 text-sm font-medium text-slate-700"><input type="checkbox" checked={form.obligatoire} onChange={(e) => setForm({ ...form, obligatoire: e.target.checked })} className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500" />Obligatoire</label>
          <label className="text-xs font-medium text-slate-700 md:col-span-4">Description<textarea required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={2} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label>
          <button disabled={saving || !form.programme_id} className="inline-flex w-fit items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"><Plus className="h-4 w-4" />Ajouter</button>
        </form>
      </SectionCard>
    </div>
    <SectionCard title={`Conditions d'admission (${items.length})`}>
      {loading ? <p className="text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="text-sm text-slate-500">Aucune condition disponible.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Condition</th><th className="py-3 pr-4">Formation</th><th className="py-3 pr-4">Obligatoire</th><th className="py-3">Action</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id} className="transition-colors hover:bg-slate-50/70"><td className="py-3.5 pr-4"><div className="flex items-center gap-2 font-medium text-[#172033]"><FileCheck className="h-4 w-4 text-indigo-600" />{item.type_condition}</div><p className="mt-0.5 text-xs text-slate-600">{item.description}{item.valeur ? ` : ${item.valeur}` : ""}</p></td><td className="py-3.5 pr-4 text-slate-600">{formations.find((formation) => formation.id === item.programme_id)?.nom || `Formation #${item.programme_id ?? item.programme_pedagogique_id}`}</td><td className="py-3.5 pr-4"><StatusBadge variant={item.obligatoire ? "warning" : "neutral"}>{item.obligatoire ? "Obligatoire" : "Facultative"}</StatusBadge></td><td className="py-3.5"><button type="button" onClick={() => void remove(item)} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><Trash2 className="h-3.5 w-3.5" /> Supprimer</button></td></tr>)}</tbody></table></div>}
    </SectionCard>
  </ResponsablePage>;
}
