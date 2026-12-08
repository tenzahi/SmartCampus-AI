"use client";

import { BarChart3 } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";

export default function ResponsableResultsPage() {
  return <ResponsablePage title="Résultats" subtitle="Suivi des résultats des entretiens du Responsable NAU."><div className="rounded-2xl border border-amber-200 bg-amber-50 p-6"><div className="flex items-center gap-2"><BarChart3 className="h-5 w-5 text-amber-700" /><h2 className="font-semibold text-amber-900">Endpoint backend manquant</h2></div><p className="mt-3 text-sm text-amber-800">Le backend ne fournit pas encore d’API pour enregistrer ou consulter les résultats d’entretien. Cette page reste volontairement informative afin de ne pas afficher de données fictives.</p></div></ResponsablePage>;
}
