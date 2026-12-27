"use client";

import CandidatePage from "@/components/CandidatePage";
import CompanionPreinscriptionPanel from "@/components/CompanionPreinscriptionPanel";
import PreinscriptionForm from "@/components/PreinscriptionForm";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { splitFullName } from "@/components/PreinscriptionForm";
import { useAuth } from "@/lib/AuthContext";

function parseFormationId(value: string | null): number | null {
  if (!value || !/^\d+$/.test(value)) return null;
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function PreRegistrationContent() {
  const { token, user } = useAuth();
  const searchParams = useSearchParams();
  const initialFormationId = parseFormationId(searchParams.get("formation"));
  const identity = { ...splitFullName(user?.full_name), email: user?.email ?? "" };

  return (
    <CandidatePage
      title="Pré-inscription"
      description="Complétez votre dossier avec l’agent accompagnateur SA-76."
    >
      <PreinscriptionForm token={token} initialFormationId={initialFormationId} defaultIdentity={identity} />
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

export default function CandidatePreRegistrationPage() {
  return (
    <Suspense fallback={null}>
      <PreRegistrationContent />
    </Suspense>
  );
}
