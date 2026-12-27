"use client";

import Link from "next/link";
import { buildLoginHref, buildRegisterHref } from "@/lib/nextRedirect";
import { DEMARCHES } from "./chatTypes";

const DESTINATIONS: Record<string, string> = {
  preinscription: "/candidate/pre-registration",
  "rendez-vous": "/candidate/appointments",
  entretien: "/candidate/interview",
};

/**
 * Connexion progressive : une démarche personnelle demande un compte. La
 * conversation reste liée à la session visiteur ; son rattachement au compte
 * n'a lieu qu'après accord explicite dans l'espace candidat.
 */
export default function AuthPromptCard({
  demarcheKey,
  onClose,
}: {
  demarcheKey: string;
  onClose: () => void;
}) {
  const demarche = DEMARCHES.find((item) => item.key === demarcheKey);
  if (!demarche) return null;
  // On revient d'abord au chat : c'est là que le visiteur accepte (ou refuse) le rattachement.
  const next = "/candidate/chat";
  const target = DESTINATIONS[demarcheKey];
  return (
    <section
      role="region"
      aria-label="Connexion requise"
      data-testid="auth-prompt"
      className="mx-auto mb-3 max-w-3xl rounded-2xl border border-indigo-200 bg-indigo-50 p-4"
    >
      <p className="text-sm font-bold text-indigo-900">Un compte est nécessaire pour {demarche.description}.</p>
      <p className="mt-1 text-xs text-indigo-800">
        Vous gardez votre conversation : après connexion, vous pourrez choisir de la rattacher à votre compte.
        Aucun rattachement n&apos;a lieu sans votre accord.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Link href={buildLoginHref(next)} data-destination={target}
          className="rounded-full bg-indigo-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-indigo-700">
          Se connecter
        </Link>
        <Link href={buildRegisterHref(next)}
          className="rounded-full border border-indigo-300 bg-white px-4 py-2 text-xs font-bold text-indigo-700 transition hover:bg-indigo-100">
          Créer un compte
        </Link>
        <button type="button" onClick={onClose}
          className="rounded-full px-3 py-2 text-xs font-semibold text-indigo-700 hover:underline">
          Continuer sans compte
        </button>
      </div>
    </section>
  );
}
