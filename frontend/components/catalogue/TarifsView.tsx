"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { listPublicFormations, listPublicProgrammesPedagogiques, listPublicTarifs, type Formation, type Tarif } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import { describeError, EmptyBlock, ErrorBlock, LoadingBlock } from "./CatalogueStates";
import { formatMontant, NOT_PROVIDED, preRegistrationHref, validityLabel } from "./catalogueData";

type Data = { formations: Formation[]; tarifs: Tarif[]; pedagogiqueToFormation: Map<number, number> };

/** Page des tarifs (SA-86) : uniquement les tarifs publiés renvoyés par `GET /tarifs`. */
export default function TarifsView({ formationsBasePath }: { formationsBasePath: string }) {
  const { token } = useAuth();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [etablissement, setEtablissement] = useState("");

  const load = useCallback(async () => {
    setError(null);
    setData(null);
    try {
      const [formations, tarifs] = await Promise.all([listPublicFormations(token), listPublicTarifs(token)]);
      const pedagogiqueToFormation = new Map<number, number>();
      const needsMapping = tarifs.some((t) => t.programme_id === null && t.programme_pedagogique_id !== null);
      if (needsMapping) {
        const lists = await Promise.all(formations.map((f) => listPublicProgrammesPedagogiques(f.id, token)));
        lists.forEach((programmes, index) =>
          programmes.forEach((p) => pedagogiqueToFormation.set(p.id, formations[index].id)),
        );
      }
      setData({ formations, tarifs, pedagogiqueToFormation });
    } catch (err) {
      setError(describeError(err));
    }
  }, [token]);

  useEffect(() => {
    // Différé : évite un setState synchrone dans l'effet (cf. page des rendez-vous).
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const groups = useMemo(() => {
    if (!data) return [];
    const byFormation = new Map<number | null, Tarif[]>();
    for (const tarif of data.tarifs) {
      const formationId =
        tarif.programme_id ??
        (tarif.programme_pedagogique_id !== null ? data.pedagogiqueToFormation.get(tarif.programme_pedagogique_id) ?? null : null);
      byFormation.set(formationId, [...(byFormation.get(formationId) ?? []), tarif]);
    }
    const needle = filter.trim().toLowerCase();
    return [...byFormation.entries()]
      .map(([formationId, tarifs]) => ({
        formation: data.formations.find((f) => f.id === formationId) ?? null,
        tarifs,
      }))
      .filter(
        (group) =>
          (!needle || (group.formation?.nom.toLowerCase().includes(needle) ?? false)) &&
          (!etablissement || group.formation?.etablissement === etablissement),
      )
      .sort((a, b) => (a.formation?.nom ?? "~").localeCompare(b.formation?.nom ?? "~"));
  }, [data, filter, etablissement]);

  const etablissements = useMemo(
    () => [...new Set((data?.formations ?? []).map((f) => f.etablissement))].sort(),
    [data],
  );

  return (
    <section aria-labelledby="tarifs-title" className="space-y-6">
      <h2 id="tarifs-title" className="sr-only">Tarifs et frais de scolarité</h2>
      {error ? (
        <ErrorBlock message={error} onRetry={() => void load()} />
      ) : !data ? (
        <LoadingBlock label="Chargement des tarifs…" />
      ) : data.tarifs.length === 0 ? (
        <EmptyBlock title="Aucun tarif n'est publié pour le moment.">
          Contactez l&apos;établissement pour obtenir les frais de scolarité.
        </EmptyBlock>
      ) : (
        <>
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            Les tarifs sont donnés à titre indicatif et doivent être confirmés auprès de l&apos;administration de l&apos;établissement.
          </p>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[240px] flex-1">
              <label htmlFor="tarifs-filter" className="mb-1 block text-xs font-semibold text-slate-600">Filtrer par formation</label>
              <input id="tarifs-filter" type="search" value={filter} onChange={(e) => setFilter(e.target.value)}
                placeholder="Nom de la formation"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200" />
            </div>
            <div className="min-w-[180px]">
              <label htmlFor="tarifs-etab" className="mb-1 block text-xs font-semibold text-slate-600">Établissement</label>
              <select
                id="tarifs-etab"
                value={etablissement}
                onChange={(e) => setEtablissement(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
              >
                <option value="">Tous</option>
                {etablissements.map((value) => (
                  <option key={value} value={value}>{value}</option>
                ))}
              </select>
            </div>
            <button type="button" onClick={() => void load()}
              className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50">
              Actualiser
            </button>
          </div>
          {groups.length === 0 ? (
            <EmptyBlock title="Aucun tarif ne correspond à ce filtre." />
          ) : (
            groups.map(({ formation, tarifs }) => (
              <article key={formation?.id ?? "general"} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-base font-extrabold text-slate-900">{formation?.nom ?? "Frais généraux"}</h3>
                    {formation && <p className="text-xs text-slate-500">{formation.etablissement} · {formation.niveau}</p>}
                  </div>
                  {formation && (
                    <div className="flex gap-2">
                      <Link href={`${formationsBasePath}/${formation.id}`}
                        className="rounded-full border border-slate-200 px-4 py-2 text-xs font-bold text-slate-700 transition hover:bg-slate-50">
                        Voir la formation
                      </Link>
                      <Link href={preRegistrationHref(formation.id)}
                        className="rounded-full bg-indigo-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-indigo-700">
                        Me préinscrire
                      </Link>
                    </div>
                  )}
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[560px] text-left text-sm">
                    <caption className="sr-only">Tarifs de {formation?.nom ?? "l'établissement"}</caption>
                    <thead className="text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th scope="col" className="py-2 pr-3">Type de frais</th>
                        <th scope="col" className="py-2 pr-3">Montant</th>
                        <th scope="col" className="py-2 pr-3">Modalités de paiement</th>
                        <th scope="col" className="py-2">Période</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {tarifs.map((tarif) => (
                        <tr key={tarif.id} className="align-top">
                          <td className="py-3 pr-3">
                            <p className="font-semibold text-slate-800">{tarif.type_frais}</p>
                            {tarif.description && <p className="text-xs text-slate-500">{tarif.description}</p>}
                          </td>
                          <td className="py-3 pr-3 font-extrabold text-indigo-700">{formatMontant(tarif.montant, tarif.devise)}</td>
                          <td className="py-3 pr-3 text-slate-600">{tarif.modalite_paiement?.trim() || <em className="text-slate-400">Modalités de paiement à confirmer auprès de l&apos;administration.</em>}</td>
                          <td className="py-3 text-xs text-slate-500">
                            {tarif.annee_academique && <span className="block">Année {tarif.annee_academique}</span>}
                            {validityLabel(tarif.date_debut_validite, tarif.date_fin_validite) ?? (!tarif.annee_academique && <em>{NOT_PROVIDED}</em>)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
            ))
          )}
        </>
      )}
    </section>
  );
}
