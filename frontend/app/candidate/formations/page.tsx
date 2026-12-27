"use client";

import CandidatePage from "@/components/CandidatePage";
import CatalogueView from "@/components/catalogue/CatalogueView";

export default function CandidateFormationsPage() {
  return (
    <CandidatePage
      title="Formations"
      description="Parcourez le catalogue, comparez les parcours et lancez votre préinscription."
    >
      <CatalogueView basePath="/candidate/formations" />
    </CandidatePage>
  );
}
