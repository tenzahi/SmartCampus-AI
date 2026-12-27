"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import FormationDetailView from "@/components/catalogue/FormationDetailView";
import PublicShell from "@/components/PublicShell";

function PublicFormationDetailContent() {
  const { id } = useParams<{ id: string }>();
  return (
    <PublicShell title="">
      <FormationDetailView id={id} backHref="/formations" />
    </PublicShell>
  );
}

export default function PublicFormationDetailPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-label="Chargement de la fiche formation"
          className="min-h-[50vh] px-4 py-6 sm:px-6"
        >
          <span className="sr-only">Chargement de la fiche formation…</span>
          <div aria-hidden="true" className="mx-auto max-w-6xl animate-pulse space-y-4">
            <div className="h-7 w-48 rounded-lg bg-slate-200" />
            <div className="h-36 rounded-2xl border border-slate-200 bg-white" />
          </div>
        </div>
      }
    >
      <PublicFormationDetailContent />
    </Suspense>
  );
}
