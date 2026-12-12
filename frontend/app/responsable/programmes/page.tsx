"use client";

import { useCallback, useEffect, useState } from "react";
import { ClipboardList } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import { listProgrammes, Programme } from "@/lib/api";

export default function ResponsableProgrammesPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<Programme[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      setItems(await listProgrammes(token));
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de charger les programmes."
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
      title="Programmes"
      subtitle="Consultez les programmes exposés par le catalogue officiel."
    >
      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <SectionCard
        title={`Catalogue des programmes (${items.length})`}
        subtitle="Consultation seule"
      >
        {loading ? (
          <p className="text-sm text-slate-500">Chargement…</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">Aucun programme disponible.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pr-4">Programme</th>
                  <th className="py-3 pr-4">Établissement</th>
                  <th className="py-3">Niveau</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => (
                  <tr
                    key={item.id}
                    className="transition-colors hover:bg-slate-50/70"
                  >
                    <td className="py-3.5 pr-4 font-medium text-[#172033]">
                      <span className="inline-flex items-center gap-2">
                        <ClipboardList className="h-4 w-4 text-indigo-600" />
                        {item.nom}
                      </span>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-600">
                      {item.etablissement}
                    </td>
                    <td className="py-3.5">
                      <StatusBadge variant="info">{item.niveau}</StatusBadge>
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
