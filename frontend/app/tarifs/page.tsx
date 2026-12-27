"use client";

import PublicShell from "@/components/PublicShell";
import TarifsView from "@/components/catalogue/TarifsView";

export default function PublicTarifsPage() {
  return (
    <PublicShell
      eyebrow="Frais de scolarité"
      title="Tarifs et modalités de paiement"
      description="Les tarifs publiés par l'établissement, avec leurs conditions de paiement."
    >
      <TarifsView formationsBasePath="/formations" />
    </PublicShell>
  );
}
