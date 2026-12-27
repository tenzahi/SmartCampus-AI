"use client";

import CandidatePage from "@/components/CandidatePage";
import { useRouter } from "next/navigation";

export default function InterviewCompletePage() {
  const router = useRouter();

  return (
    <CandidatePage title="Entretien terminé" description="Merci pour votre participation">
      <div className="max-w-2xl mx-auto text-center space-y-8">
        <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-sm">
          <div className="space-y-6">
            <div className="flex justify-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-8 h-8">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
              </div>
            </div>

            <div>
              <h2 className="text-2xl font-semibold text-slate-900 mb-4">
                Entretien terminé avec succès
              </h2>
              <p className="text-slate-600 leading-6">
                Merci d&apos;avoir complété votre entretien d&apos;évaluation.
                Vos réponses ont été enregistrées et seront examinées par notre équipe.
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-center gap-3">
              <button
                onClick={() => router.push("/candidate/interview/reports")}
                className="candidate-primary-button rounded-xl px-8 py-4 text-base font-semibold"
              >
                Suivre mon rapport d&apos;entretien
              </button>
              <button
                onClick={() => router.push("/candidate/dashboard")}
                className="rounded-xl border border-slate-200 px-8 py-4 text-base font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                Retour au tableau de bord
              </button>
            </div>
          </div>
        </div>
      </div>
    </CandidatePage>
  );
}
