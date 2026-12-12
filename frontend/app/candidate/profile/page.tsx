"use client";

import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";

export default function CandidateProfilePage() {
  const { user } = useAuth();

  return (
    <CandidatePage
      title="Mon profil"
      description="Consultez les informations associées à votre compte candidat."
    >
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h2 className="text-base font-semibold text-slate-900">
          Informations personnelles
        </h2>
        <dl className="mt-5 grid gap-5 sm:grid-cols-2">
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Nom complet
            </dt>
            <dd className="mt-1 break-words text-sm text-slate-900">
              {user?.full_name || "Non renseigné"}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Adresse courriel
            </dt>
            <dd className="mt-1 break-all text-sm text-slate-900">
              {user?.email || "Non renseignée"}
            </dd>
          </div>
        </dl>
        <p className="mt-6 border-t border-slate-100 pt-4 text-xs leading-5 text-slate-500">
          Ces informations sont gérées par votre compte. Cette page permet leur
          consultation; aucune modification n’est disponible dans l’API actuelle.
        </p>
      </section>
    </CandidatePage>
  );
}
