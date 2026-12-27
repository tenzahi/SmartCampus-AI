"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { listPublicFormations, type Formation } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import { describeError, EmptyBlock, ErrorBlock, LoadingBlock } from "./CatalogueStates";
import { preRegistrationHref } from "./catalogueData";

/** Catalogue des formations (SA-86). `basePath` : /formations (public) ou /candidate/formations. */
export default function CatalogueView({ basePath }: { basePath: string }) {
  const { token } = useAuth();
  const [formations, setFormations] = useState<Formation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [niveau, setNiveau] = useState("");
  const [etablissement, setEtablissement] = useState("");

  const load = useCallback(async () => {
    setError(null);
    setFormations(null);
    try {
      setFormations(await listPublicFormations(token));
    } catch (err) {
      setError(describeError(err));
    }
  }, [token]);

  useEffect(() => {
    // Différé : évite un setState synchrone dans l'effet (cf. page des rendez-vous).
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const niveaux = useMemo(() => [...new Set((formations ?? []).map((f) => f.niveau))].sort(), [formations]);
  const etablissements = useMemo(
    () => [...new Set((formations ?? []).map((f) => f.etablissement))].sort(),
    [formations],
  );
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (formations ?? []).filter(
      (f) =>
        (!needle || f.nom.toLowerCase().includes(needle)) &&
        (!niveau || f.niveau === niveau) &&
        (!etablissement || f.etablissement === etablissement),
    );
  }, [formations, query, niveau, etablissement]);

  const hasFilters = Boolean(query || niveau || etablissement);

  return (
    <section aria-labelledby="catalogue-title" className="space-y-6">
      <h2 id="catalogue-title" className="sr-only">Catalogue des formations</h2>

      <form
        role="search"
        onSubmit={(event) => event.preventDefault()}
        className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:grid-cols-[1fr_200px_200px_auto]"
      >
        <div>
          <label htmlFor="catalogue-search" className="mb-1 block text-xs font-semibold text-slate-600">Rechercher par nom</label>
          <input
            id="catalogue-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Ex. Informatique, Gestion…"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          />
        </div>
        <div>
          <label htmlFor="catalogue-niveau" className="mb-1 block text-xs font-semibold text-slate-600">Niveau</label>
          <select id="catalogue-niveau" value={niveau} onChange={(event) => setNiveau(event.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200">
            <option value="">Tous les niveaux</option>
            {niveaux.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="catalogue-etab" className="mb-1 block text-xs font-semibold text-slate-600">Établissement</label>
          <select id="catalogue-etab" value={etablissement} onChange={(event) => setEtablissement(event.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200">
            <option value="">Tous</option>
            {etablissements.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </div>
        <div className="flex items-end gap-2">
          <button type="button" disabled={!hasFilters}
            onClick={() => { setQuery(""); setNiveau(""); setEtablissement(""); }}
            className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">
            Réinitialiser
          </button>
          <button type="button" onClick={() => void load()}
            className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:bg-slate-50">
            Actualiser
          </button>
        </div>
      </form>

      {error ? (
        <ErrorBlock message={error} onRetry={() => void load()} />
      ) : formations === null ? (
        <LoadingBlock label="Chargement des formations…" />
      ) : formations.length === 0 ? (
        <EmptyBlock title="Aucune formation n'est publiée pour le moment.">
          Revenez bientôt ou posez vos questions à l&apos;assistant.
        </EmptyBlock>
      ) : filtered.length === 0 ? (
        <EmptyBlock title="Aucune formation ne correspond à votre recherche.">
          Modifiez ou réinitialisez les filtres.
        </EmptyBlock>
      ) : (
        <>
          <p className="text-sm text-slate-500" aria-live="polite">
            {filtered.length} formation{filtered.length > 1 ? "s" : ""}
          </p>
          <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {filtered.map((formation) => (
              <li key={formation.id} className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:shadow-md">
                <div className="mb-3 flex flex-wrap gap-2">
                  <span className="rounded-full bg-indigo-50 px-3 py-1 text-[11px] font-bold text-indigo-700">{formation.etablissement}</span>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-[11px] font-bold text-slate-600">{formation.niveau}</span>
                </div>
                <h3 className="text-base font-extrabold text-slate-900">{formation.nom}</h3>
                <p className="mt-2 line-clamp-3 flex-1 text-sm text-slate-600">
                  {formation.description?.trim() || <em className="text-slate-400">Description non renseignée</em>}
                </p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Link href={`${basePath}/${formation.id}`}
                    className="rounded-full bg-indigo-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600">
                    Voir la fiche
                  </Link>
                  <Link href={preRegistrationHref(formation.id)}
                    className="rounded-full border border-indigo-200 px-4 py-2 text-xs font-bold text-indigo-700 transition hover:bg-indigo-50">
                    Me préinscrire
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
