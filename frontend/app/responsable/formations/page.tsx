"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { BookOpen, Pencil, Plus, Trash2, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import { createFormation, deleteFormation, Formation, listFormations, updateFormation } from "@/lib/api";

const emptyForm = { nom: "", etablissement: "IIT", niveau: "", description: "" };

export default function ResponsableFormationsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Formation[]>([]);
  const [form, setForm] = useState(emptyForm);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try { setItems(await listFormations(token)); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de charger les formations."); } finally { setLoading(false); }
  }, [token]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);

  function edit(item: Formation) { setEditingId(item.id); setForm({ nom: item.nom, etablissement: item.etablissement, niveau: item.niveau, description: item.description || "" }); setSuccess(""); }
  function reset() { setEditingId(null); setForm(emptyForm); }

  async function submit(event: FormEvent) {
    event.preventDefault(); if (!token) return; setSaving(true); setError(""); setSuccess("");
    try { if (editingId === null) await createFormation({ ...form, description: form.description || null }, token); else await updateFormation(editingId, { ...form, description: form.description || null }, token); reset(); setSuccess("La formation a été enregistrée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible d’enregistrer la formation."); } finally { setSaving(false); }
  }

  async function remove(item: Formation) { if (!token || !window.confirm(`Supprimer la formation « ${item.nom} » ?`)) return; setError(""); try { await deleteFormation(item.id, token); setSuccess("La formation a été supprimée."); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de supprimer la formation."); } }

  return <ResponsablePage title="Formations" subtitle="Gérez les formations via les opérations autorisées du catalogue.">
    {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
    {success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}
    <div className="mb-6">
      <SectionCard title={editingId === null ? "Ajouter une formation" : "Modifier la formation"}>
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-4">
          <div className="md:col-span-2"><label className="text-xs font-medium text-slate-700">Nom<input required value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label></div>
          <label className="text-xs font-medium text-slate-700">Établissement<select value={form.etablissement} onChange={(e) => setForm({ ...form, etablissement: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"><option value="IIT">IIT</option><option value="ISB">ISB</option></select></label>
          <label className="text-xs font-medium text-slate-700">Niveau<input required value={form.niveau} onChange={(e) => setForm({ ...form, niveau: e.target.value })} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label>
          <label className="text-xs font-medium text-slate-700 md:col-span-4">Description<textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={2} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" /></label>
          <div className="flex gap-2 md:col-span-4"><button disabled={saving} className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"><Plus className="h-4 w-4" />{editingId === null ? "Ajouter" : "Enregistrer"}</button>{editingId !== null && <button type="button" onClick={reset} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2 text-sm text-slate-700 transition hover:bg-slate-50"><X className="h-4 w-4" />Annuler</button>}</div>
        </form>
      </SectionCard>
    </div>
    <SectionCard title={`Formations (${items.length})`}>
      {loading ? <p className="text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="text-sm text-slate-500">Aucune formation disponible.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Formation</th><th className="py-3 pr-4">Établissement</th><th className="py-3 pr-4">Niveau</th><th className="py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id} className="transition-colors hover:bg-slate-50/70"><td className="py-3.5 pr-4"><div className="flex items-center gap-2 font-medium text-[#172033]"><BookOpen className="h-4 w-4 text-indigo-600" />{item.nom}</div><p className="mt-0.5 text-xs text-slate-500">{item.description || "Sans description"}</p></td><td className="py-3.5 pr-4 text-slate-600">{item.etablissement}</td><td className="py-3.5 pr-4"><StatusBadge variant="info">{item.niveau}</StatusBadge></td><td className="py-3.5"><button type="button" onClick={() => edit(item)} className="mr-3 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"><Pencil className="h-3.5 w-3.5" /> Modifier</button><button type="button" onClick={() => void remove(item)} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><Trash2 className="h-3.5 w-3.5" /> Supprimer</button></td></tr>)}</tbody></table></div>}
    </SectionCard>
  </ResponsablePage>;
}
