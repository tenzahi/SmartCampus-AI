"use client";

import Link from "next/link";
import { ArrowRight, Calendar, Video } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard } from "@/components/ui/ResponsableUI";

export default function ResponsableInterviewsPage() {
  return (
    <ResponsablePage
      title="Résultats des entretiens"
      subtitle="Planification et suivi des entretiens candidats"
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <SectionCard
          title="Planification des entretiens"
          subtitle="Gérez vos créneaux de disponibilité et rendez-vous"
        >
          <div className="flex items-start gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Calendar className="h-5 w-5" />
            </div>
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                Consultez les créneaux disponibles, ajoutez de nouvelles plages
                horaires et suivez les rendez-vous réservés par les candidats.
              </p>
              <Link
                href="/responsable/appointments"
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
              >
                Gérer les rendez-vous
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </SectionCard>

        <SectionCard
          title="Évaluation et résultats (SA-78 / SA-79 / SA-80)"
          subtitle="Module d'évaluation des entretiens"
        >
          <div className="flex items-start gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
              <Video className="h-5 w-5" />
            </div>
            <p className="text-sm text-slate-600">
              Les endpoints backend d&apos;évaluation des entretiens (banque de
              questions, sessions interactives et rapports d&apos;entretien) ne
              sont pas encore déployés dans ce sprint. Dès leur activation, vous
              pourrez enregistrer ici les observations et décisions officielles.
            </p>
          </div>
        </SectionCard>
      </div>
    </ResponsablePage>
  );
}
