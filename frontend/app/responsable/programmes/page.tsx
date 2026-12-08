"use client";

import { useCallback, useEffect, useState } from "react";
import { ClipboardList } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";
import { listProgrammes, Programme } from "@/lib/api";

export default function ResponsableProgrammesPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Programme[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => { if (!token) return; setLoading(true); try { setItems(await listProgrammes(token)); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de charger les programmes."); } finally { setLoading(false); } }, [token]);
  useEffect(() => { void load(); }, [load]);
  return <ResponsablePage title="Programmes" subtitle="Consultez les programmes exposés par le catalogue officiel.">{error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}<div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">{loading ? <p className="p-5 text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="p-5 text-sm text-slate-500">Aucun programme disponible.</p> : <table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Programme</th><th className="px-5 py-3">Établissement</th><th className="px-5 py-3">Niveau</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id}><td className="px-5 py-4 font-medium text-slate-900"><ClipboardList className="mr-2 inline h-4 w-4 text-indigo-600" />{item.nom}</td><td className="px-5 py-4">{item.etablissement}</td><td className="px-5 py-4">{item.niveau}</td></tr>)}</tbody></table>}</div></ResponsablePage>;
}
