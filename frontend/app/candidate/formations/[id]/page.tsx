"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import CandidatePage from "@/components/CandidatePage";
import FormationDetailView from "@/components/catalogue/FormationDetailView";

function CandidateFormationDetailContent() {
  const { id } = useParams<{ id: string }>();
  return (
    <CandidatePage title="Fiche formation" description="" showHeader={false}>
      <FormationDetailView id={id} backHref="/candidate/formations" />
    </CandidatePage>
  );
}

export default function CandidateFormationDetailPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-label="Chargement de la fiche formation"
          className="min-h-[50vh] px-4 py-6 sm:px-6"
        >
          <span className="sr-only">Chargement de la fiche formation…</span>
          <div aria-hidden="true" className="animate-pulse space-y-4">
            <div className="h-7 w-48 rounded-lg bg-indigo-100" />
            <div className="h-36 rounded-2xl bg-gradient-to-br from-indigo-100 to-violet-100" />
          </div>
        </div>
      }
    >
      <CandidateFormationDetailContent />
    </Suspense>
  );
}
