"use client";

import { useCallback, useEffect, useState } from "react";
import { Tag } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";
import { listTarifs, Tarif } from "@/lib/api";

export default function ResponsableTarifsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Tarif[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => { if (!token) return; setLoading(true); try { setItems(await listTarifs(token)); } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de charger les tarifs."); } finally { setLoading(false); } }, [token]);
  useEffect(() => { void load(); }, [load]);
  return <ResponsablePage title="Tarifs" subtitle="Consultez les tarifs publiés et actuellement valides.">{error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}<div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">{loading ? <p className="p-5 text-sm text-slate-500">Chargement…</p> : items.length === 0 ? <p className="p-5 text-sm text-slate-500">Aucun tarif publié disponible.</p> : <table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-5 py-3">Type</th><th className="px-5 py-3">Montant</th><th className="px-5 py-3">Année</th><th className="px-5 py-3">Modalité</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id}><td className="px-5 py-4"><Tag className="mr-2 inline h-4 w-4 text-indigo-600" />{item.type_frais}<p className="text-xs text-slate-500">{item.description || "Sans description"}</p></td><td className="px-5 py-4 font-medium">{item.montant} {item.devise}</td><td className="px-5 py-4">{item.annee_academique || "—"}</td><td className="px-5 py-4">{item.modalite_paiement || "—"}</td></tr>)}</tbody></table>}</div></ResponsablePage>;
}
