import Link from "next/link";
import EvaluatorPage from "@/components/EvaluatorPage";

const sections = [
  {
    href: "/candidate/interview/questions",
    title: "Banque de questions",
    description:
      "Créer, modifier, activer ou désactiver les questions utilisées pendant les entretiens.",
  },
  {
    href: "/candidate/interview/criteria",
    title: "Critères d'évaluation",
    description:
      "Définir les critères et les scores maximaux utilisés pour évaluer les réponses des candidats.",
  },
  {
    href: "/responsable/evaluations",
    title: "Évaluations des entretiens",
    description:
      "Consulter les entretiens terminés en attente d'évaluation et accéder aux rapports de compétences.",
  },
  {
    href: "/responsable/appointments",
    title: "Rendez-vous",
    description:
      "Gérer les créneaux de disponibilité et les rendez-vous réservés par les candidats.",
  },
];

export default function ResponsableInterviewsPage() {
  return (
    <EvaluatorPage
      title="Entretiens"
      description="Gérez la banque de questions et les critères d'évaluation des entretiens."
    >
      <div className="grid gap-4 md:grid-cols-2">
        {sections.map((section) => (
          <Link
            key={section.href}
            href={section.href}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-indigo-200 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
          >
            <h2 className="text-lg font-semibold text-slate-950">
              {section.title}
            </h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              {section.description}
            </p>
            <span className="mt-4 inline-block text-sm font-semibold text-indigo-600">
              Ouvrir
            </span>
          </Link>
        ))}
      </div>
    </EvaluatorPage>
  );
}
