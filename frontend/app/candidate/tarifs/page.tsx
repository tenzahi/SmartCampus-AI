"use client";

import CandidatePage from "@/components/CandidatePage";
import TarifsView from "@/components/catalogue/TarifsView";

export default function CandidateTarifsPage() {
  return (
    <CandidatePage
      title="Tarifs"
      description="Frais de scolarité, modalités de paiement et périodes de validité."
    >
      <TarifsView formationsBasePath="/candidate/formations" />
    </CandidatePage>
  );
}
