"use client";

import { useCallback, useEffect, useState } from "react";
import { Tag } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import { listTarifs, Tarif } from "@/lib/api";

export default function ResponsableTarifsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Tarif[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      setItems(await listTarifs(token));
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de charger les tarifs."
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  return (
    <ResponsablePage
      title="Tarifs"
      subtitle="Consultez les tarifs publiés et actuellement valides."
    >
      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <SectionCard title={`Grille tarifaire (${items.length})`}>
        {loading ? (
          <p className="text-sm text-slate-500">Chargement…</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">
            Aucun tarif publié disponible.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pr-4">Type</th>
                  <th className="py-3 pr-4">Montant</th>
                  <th className="py-3 pr-4">Année</th>
                  <th className="py-3">Modalité</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => (
                  <tr
                    key={item.id}
                    className="transition-colors hover:bg-slate-50/70"
                  >
                    <td className="py-3.5 pr-4">
                      <div className="flex items-center gap-2 font-medium text-[#172033]">
                        <Tag className="h-4 w-4 text-indigo-600" />
                        {item.type_frais}
                      </div>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {item.description || "Sans description"}
                      </p>
                    </td>
                    <td className="py-3.5 pr-4">
                      <StatusBadge variant="info">
                        {item.montant} {item.devise}
                      </StatusBadge>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-700">
                      {item.annee_academique || "—"}
                    </td>
                    <td className="py-3.5 text-slate-600">
                      {item.modalite_paiement || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </ResponsablePage>
  );
}
