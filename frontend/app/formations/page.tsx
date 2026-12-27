"use client";

import CatalogueView from "@/components/catalogue/CatalogueView";
import PublicShell from "@/components/PublicShell";

export default function PublicFormationsPage() {
  return (
    <PublicShell
      eyebrow="Catalogue"
      title="Nos formations"
      description="Découvrez les formations de l'établissement, sans créer de compte."
    >
      <CatalogueView basePath="/formations" />
    </PublicShell>
  );
}
