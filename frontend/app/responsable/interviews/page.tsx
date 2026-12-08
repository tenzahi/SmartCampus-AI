"use client";

import Link from "next/link";
import { Calendar, Video } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";

export default function ResponsableInterviewsPage() {
  return <ResponsablePage title="Entretiens" subtitle="Planifiez les rendez-vous depuis l’espace Responsable NAU.">
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><div className="flex items-center gap-2"><Video className="h-5 w-5 text-indigo-600" /><h2 className="font-semibold text-slate-900">Planification disponible</h2></div><p className="mt-3 text-sm text-slate-600">La création des créneaux, leur consultation et la confirmation des rendez-vous utilisent les API SA-75 existantes.</p><Link href="/responsable/appointments" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white"><Calendar className="h-4 w-4" />Gérer les rendez-vous</Link></div>
    <div className="mt-5 rounded-2xl border border-amber-200 bg-amber-50 p-6"><h2 className="font-semibold text-amber-900">Résultats d’entretien indisponibles</h2><p className="mt-2 text-sm text-amber-800">Aucun endpoint backend de saisie ou de rapport d’entretien n’est actuellement disponible. Les fonctionnalités SA-78 à SA-80 ne sont donc pas simulées ici.</p></div>
  </ResponsablePage>;
}
