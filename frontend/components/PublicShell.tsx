import type { ReactNode } from "react";
import Navbar from "@/components/Navbar";
import PageHeader from "@/components/PageHeader";

/** Coque des pages publiques (visiteurs et candidats) : navigation + contenu centré. */
export default function PublicShell({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />
      <main className="mx-auto w-full max-w-[1280px] px-4 py-8 md:px-8">
        {title && <PageHeader eyebrow={eyebrow} title={title} description={description} />}
        {children}
      </main>
    </div>
  );
}
