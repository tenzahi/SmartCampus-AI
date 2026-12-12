"use client";

import { BarChart3 } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard } from "@/components/ui/ResponsableUI";

export default function ResponsableResultsPage() {
  return (
    <ResponsablePage
      title="Résultats"
      subtitle="Suivi des résultats des entretiens du Responsable NAU."
    >
      <SectionCard
        title="Endpoint backend manquant"
        subtitle="Module d'évaluation des entretiens"
        action={
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <BarChart3 className="h-5 w-5" />
          </div>
        }
      >
        <p className="text-sm text-slate-600">
          Le backend ne fournit pas encore d&apos;API pour enregistrer ou
          consulter les résultats d&apos;entretien. Cette page reste
          volontairement informative afin de ne pas afficher de données
          fictives.
        </p>
      </SectionCard>
    </ResponsablePage>
  );
}
