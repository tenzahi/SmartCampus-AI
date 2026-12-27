"use client";

import Link from "next/link";
import type { OrientationResult } from "@/lib/api";
import { preRegistrationHref } from "@/components/catalogue/catalogueData";

export default function RecommendationResults({ result }: { result: OrientationResult }) {
  return (
    <section aria-labelledby="orientation-results" className="space-y-5" data-testid="orientation-results">
      <h2 id="orientation-results" className="text-lg font-extrabold text-slate-900">Vos recommandations</h2>

      {result.recommendations.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
          <p className="font-semibold text-slate-700">Aucune recommandation pour le moment</p>
          <p className="mt-1">{result.message}</p>
          <Link href="/candidate/chat" className="mt-3 inline-block font-semibold text-indigo-600 hover:text-indigo-800">
            Poser la question à l&apos;assistant →
          </Link>
        </div>
      ) : (
        <>
          <p className="text-xs text-slate-500">
            Ces formations sont proposées par recoupement de votre profil avec le catalogue publié. Aucune note de
            compatibilité n&apos;est calculée : chaque recommandation est justifiée ci-dessous.
          </p>
          <ol className="space-y-4">
            {result.recommendations.map((rec, index) => (
              <li key={rec.formation_id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold text-indigo-600">Recommandation {index + 1}</p>
                    <h3 className="text-base font-extrabold text-slate-900">{rec.nom}</h3>
                    <p className="text-xs text-slate-500">{rec.etablissement} · {rec.niveau}</p>
                  </div>
                  {rec.score !== null && (
                    <p className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
                      Score fourni par le service : {rec.score}
                    </p>
                  )}
                </div>

                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div>
                    <h4 className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-500">Pourquoi cette formation</h4>
                    <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                      {rec.reasons.map((reason) => <li key={reason}>{reason}</li>)}
                    </ul>
                  </div>
                  <div>
                    <h4 className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-500">Prérequis et conditions publiés</h4>
                    {rec.prerequisites.length === 0 ? (
                      <p className="text-sm italic text-slate-500">Aucune condition publiée.</p>
                    ) : (
                      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                        {rec.prerequisites.map((c) => (
                          <li key={`${c.type_condition}-${c.description}`}>
                            {c.description}{c.valeur ? ` — ${c.valeur}` : ""}{" "}
                            <span className="text-xs text-slate-500">({c.obligatoire ? "obligatoire" : "facultatif"})</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {rec.gaps.length > 0 && (
                  <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3">
                    <h4 className="text-xs font-bold text-amber-800">Points à vérifier ou informations manquantes</h4>
                    <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-amber-900">
                      {rec.gaps.map((gap) => <li key={gap}>{gap}</li>)}
                    </ul>
                  </div>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  <Link href={`/candidate/formations/${rec.formation_id}`}
                    className="rounded-full border border-slate-200 px-4 py-2 text-xs font-bold text-slate-700 transition hover:bg-slate-50">
                    Voir la fiche
                  </Link>
                  <Link href={preRegistrationHref(rec.formation_id)}
                    className="rounded-full bg-indigo-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-indigo-700">
                    Continuer vers la préinscription
                  </Link>
                </div>
              </li>
            ))}
          </ol>
        </>
      )}

      {result.follow_up_questions.length > 0 && (
        <aside className="rounded-2xl border border-indigo-100 bg-indigo-50 p-5" aria-label="Informations complémentaires demandées">
          <h3 className="text-sm font-bold text-indigo-900">Pour affiner vos recommandations</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-indigo-900">
            {result.follow_up_questions.map((question) => <li key={question}>{question}</li>)}
          </ul>
          <p className="mt-3 text-xs text-indigo-800">
            Complétez le formulaire ci-dessus, ou répondez directement à{" "}
            <Link href="/candidate/chat" className="font-bold underline">l&apos;assistant</Link>.
          </p>
        </aside>
      )}
    </section>
  );
}
