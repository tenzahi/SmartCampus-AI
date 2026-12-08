"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { BookOpen, Pencil, Plus, Trash2, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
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
  useEffect(() => { void load(); }, [load]);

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
    <form onSubmit={submit} className="mb-6 grid gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-4">
      <div className="md:col-span-2"><label className="text-sm font-medium text-slate-700">Nom<input required value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label></div>
      <label className="text-sm font-medium text-slate-700">Établissement<select value={form.etablissement} onChange={(e) => setForm({ ...form, etablissement: e.target.value })} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"><option value="IIT">IIT</option><option value="ISB">ISB</option></select></label>
      <label className="text-sm font-medium text-slate-700">Niveau<input required value={form.niveau} onChange={(e) => setForm({ ...form, niveau: e.target.value })} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
      <label className="text-sm font-medium text-slate-700 md:col-span-4">Description<textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={2} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
      <div className="flex gap-2 md:col-span-4"><button disabled={saving} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"><Plus className="h-4 w-4" />{editingId === null ? "Ajouter" : "Enregistrer"}</button>{editingId !== null && <button type="button" onClick={reset} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-4 py-2 text-sm"><X className="h-4 w-4" />Annuler</button>}</div>
    </form>
    <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">{loading ? <p className="p-5 text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="p-5 text-sm text-slate-500">Aucune formation disponible.</p> : <table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Formation</th><th className="px-5 py-3">Établissement</th><th className="px-5 py-3">Niveau</th><th className="px-5 py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id}><td className="px-5 py-4"><div className="flex items-center gap-2 font-medium text-slate-900"><BookOpen className="h-4 w-4 text-indigo-600" />{item.nom}</div><p className="text-xs text-slate-500">{item.description || "Sans description"}</p></td><td className="px-5 py-4">{item.etablissement}</td><td className="px-5 py-4">{item.niveau}</td><td className="px-5 py-4"><button type="button" onClick={() => edit(item)} className="mr-3 text-indigo-600"><Pencil className="inline h-4 w-4" /> Modifier</button><button type="button" onClick={() => void remove(item)} className="text-rose-600"><Trash2 className="inline h-4 w-4" /> Supprimer</button></td></tr>)}</tbody></table>}</div>
  </ResponsablePage>;
}
