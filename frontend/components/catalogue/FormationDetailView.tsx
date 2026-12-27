"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useAuth } from "@/lib/AuthContext";
import { describeError, EmptyBlock, ErrorBlock, LoadingBlock } from "./CatalogueStates";
import {
  formatMontant,
  groupBy,
  loadFormationDetail,
  NOT_PROVIDED,
  preRegistrationHref,
  validityLabel,
  type FormationDetail,
} from "./catalogueData";
import type { ConditionAdmission } from "@/lib/api";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 text-base font-extrabold text-slate-900">{title}</h2>
      {children}
    </section>
  );
}

function ConditionList({ items, empty }: { items: ConditionAdmission[]; empty: string }) {
  if (items.length === 0) return <p className="text-sm italic text-slate-500">{empty}</p>;
  return (
    <ul className="space-y-2">
      {items.map((condition) => (
        <li key={condition.id} className="rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{condition.description}</span>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${condition.obligatoire ? "bg-rose-50 text-rose-700" : "bg-slate-200 text-slate-600"}`}>
              {condition.obligatoire ? "Obligatoire" : "Facultatif"}
            </span>
          </div>
          {condition.valeur && <p className="mt-1 text-slate-600">{condition.valeur}</p>}
          {validityLabel(condition.date_debut_validite, condition.date_fin_validite) && (
            <p className="mt-1 text-xs text-slate-500">{validityLabel(condition.date_debut_validite, condition.date_fin_validite)}</p>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Fiche détaillée (SA-86). N'affiche que des données de l'API ; le reste est « Non renseigné ». */
export default function FormationDetailView({ id, backHref }: { id: string; backHref: string }) {
  const { token } = useAuth();
  const [detail, setDetail] = useState<FormationDetail | null>(null);
  const [error, setError] = useState<{ message: string; notFound: boolean } | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setDetail(null);
    try {
      setDetail(await loadFormationDetail(id, token));
    } catch (err) {
      const status = typeof err === "object" && err !== null && "status" in err ? (err as { status: number }).status : 0;
      setError({ message: describeError(err), notFound: status === 404 });
    }
  }, [id, token]);

  useEffect(() => {
    // Différé : évite un setState synchrone dans l'effet (cf. page des rendez-vous).
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const back = (
    <Link href={backHref} className="text-sm font-semibold text-indigo-600 hover:text-indigo-800">
      ← Retour au catalogue
    </Link>
  );

  if (error) {
    return (
      <div className="space-y-4">
        {back}
        {error.notFound ? (
          <EmptyBlock title="Cette formation n'existe pas ou n'est plus publiée." />
        ) : (
          <ErrorBlock message={error.message} onRetry={() => void load()} />
        )}
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="space-y-4">
        {back}
        <LoadingBlock label="Chargement de la formation…" />
      </div>
    );
  }

  const { formation, specialites, programmes, prerequisites, admissionConditions, tarifs } = detail;

  return (
    <div className="space-y-6">
      {back}
      <header className="rounded-3xl bg-gradient-to-br from-indigo-600 to-violet-700 p-6 text-white shadow-lg sm:p-8">
        <div className="mb-3 flex flex-wrap gap-2">
          <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-bold">{formation.etablissement}</span>
          <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-bold">{formation.niveau}</span>
        </div>
        <h1 className="text-2xl font-extrabold sm:text-3xl">{formation.nom}</h1>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href={preRegistrationHref(formation.id)}
            className="rounded-full bg-white px-5 py-2.5 text-sm font-bold text-indigo-700 transition hover:bg-indigo-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">
            Commencer ma préinscription
          </Link>
          <Link href={`/candidate/orientation`}
            className="rounded-full border border-white/40 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-white/10">
            Cette formation me convient-elle ?
          </Link>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <div className="space-y-6">
          <Section title="Présentation">
            {formation.description?.trim() ? (
              <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">{formation.description}</p>
            ) : (
              <p className="text-sm italic text-slate-500">Description : {NOT_PROVIDED}</p>
            )}
          </Section>

          <Section title="Spécialités">
            {specialites.length === 0 ? (
              <p className="text-sm italic text-slate-500">Aucune spécialité renseignée.</p>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {specialites.map((specialite) => (
                  <li key={specialite.id} className="rounded-xl bg-slate-50 p-3 text-sm">
                    <p className="font-semibold text-slate-800">{specialite.nom}</p>
                    {specialite.description && <p className="mt-1 text-slate-600">{specialite.description}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Programme et matières">
            {programmes.length === 0 ? (
              <p className="text-sm italic text-slate-500">Aucun programme pédagogique n&apos;est renseigné.</p>
            ) : (
              <div className="space-y-5">
                {programmes.map((programme) => {
                  const bySemester = groupBy(programme.matieres, (matiere) => matiere.semestre ?? 0);
                  return (
                    <article key={programme.id}>
                      <h3 className="text-sm font-bold text-slate-900">
                        {programme.nom}
                        <span className="ml-2 text-xs font-medium text-slate-500">
                          {programme.niveau_etude} · {programme.annee_academique}
                        </span>
                      </h3>
                      {programme.description && <p className="mt-1 text-sm text-slate-600">{programme.description}</p>}
                      {programme.matieres.length === 0 ? (
                        <p className="mt-2 text-sm italic text-slate-500">Matières non renseignées.</p>
                      ) : (
                        [...bySemester.entries()].sort(([a], [b]) => a - b).map(([semestre, matieres]) => (
                          <div key={semestre} className="mt-3">
                            <p className="mb-1 text-xs font-bold uppercase tracking-wide text-indigo-700">
                              {semestre ? `Semestre ${semestre}` : "Semestre non précisé"}
                            </p>
                            <ul className="divide-y divide-slate-100 rounded-xl border border-slate-100">
                              {matieres.map((matiere) => (
                                <li key={matiere.id} className="flex flex-wrap items-baseline justify-between gap-2 px-3 py-2 text-sm">
                                  <span className="font-medium text-slate-800">{matiere.nom}</span>
                                  <span className="text-xs text-slate-500">
                                    {matiere.credits != null && `${matiere.credits} crédits`}
                                    {matiere.volume_horaire != null && ` · ${matiere.volume_horaire} h`}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </Section>
        </div>

        <aside className="space-y-6">
          <Section title="Prérequis">
            <ConditionList items={prerequisites} empty="Aucun prérequis publié." />
          </Section>
          <Section title="Conditions d'admission">
            <ConditionList items={admissionConditions} empty="Aucune condition d'admission publiée." />
          </Section>
          <Section title="Frais et paiement">
            {tarifs.length === 0 ? (
              <p className="text-sm italic text-slate-500">Aucun tarif publié pour cette formation.</p>
            ) : (
              <ul className="space-y-3">
                {tarifs.map((tarif) => (
                  <li key={tarif.id} className="rounded-xl bg-slate-50 p-3 text-sm">
                    <p className="text-lg font-extrabold text-indigo-700">{formatMontant(tarif.montant, tarif.devise)}</p>
                    <p className="font-semibold text-slate-800">{tarif.type_frais}</p>
                    {tarif.annee_academique && <p className="text-xs text-slate-500">Année {tarif.annee_academique}</p>}
                    <p className="mt-1 text-slate-600">
                      Paiement : {tarif.modalite_paiement?.trim() || <em>{NOT_PROVIDED}</em>}
                    </p>
                    {validityLabel(tarif.date_debut_validite, tarif.date_fin_validite) && (
                      <p className="mt-1 text-xs text-slate-500">{validityLabel(tarif.date_debut_validite, tarif.date_fin_validite)}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <Link href="/tarifs" className="mt-3 inline-block text-xs font-semibold text-indigo-600 hover:text-indigo-800">
              Voir tous les tarifs →
            </Link>
          </Section>
          <Section title="Autres informations">
            <dl className="space-y-1 text-sm text-slate-500">
              {["Durée", "Objectifs", "Compétences développées"].map((label) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="font-semibold text-slate-600">{label}</dt>
                  <dd className="italic">{NOT_PROVIDED}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-xs text-slate-400">Ces informations ne sont pas encore publiées par l&apos;établissement.</p>
          </Section>
        </aside>
      </div>
    </div>
  );
}
