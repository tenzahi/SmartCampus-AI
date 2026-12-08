"use client";

import CandidatePage from "@/components/CandidatePage";
import CompanionPreinscriptionPanel from "@/components/CompanionPreinscriptionPanel";
import PreinscriptionForm from "@/components/PreinscriptionForm";
import { useAuth } from "@/lib/AuthContext";

export default function CandidatePreRegistrationPage() {
  const { token } = useAuth();

  return (
    <CandidatePage
      title="Pré-inscription"
      description="Complétez votre dossier avec l’agent accompagnateur SA-76."
    >
      <PreinscriptionForm token={token} />
      <section className="mt-8 rounded-2xl border border-slate-200 bg-slate-50 p-5">
        <h2 className="text-lg font-semibold text-slate-900">Besoin d’accompagnement ?</h2>
        <p className="mb-4 mt-1 text-sm text-slate-600">
          L’agent conversationnel existant peut vous aider à préparer votre dossier.
        </p>
        <CompanionPreinscriptionPanel token={token} />
      </section>
    </CandidatePage>
  );
}
