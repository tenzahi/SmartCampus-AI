"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/AuthContext";
import CandidatePage from "@/components/CandidatePage";
import { useRouter } from "next/navigation";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function InterviewPage() {
  const { token, isLoading } = useAuth();
  const router = useRouter();
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  // Sécurité : Si pas de token, on renvoie au login
  useEffect(() => {
    if (!isLoading && !token) {
      router.push("/login");
    }
  }, [isLoading, token, router]);

  if (isLoading) {
    return (
      <CandidatePage title="Entretien" description="Chargement...">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      </CandidatePage>
    );
  }

  if (!token) {
    return null; // On attend la redirection
  }

  const startInterview = async () => {
    setStarting(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/interview/session`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors du démarrage de l'entretien");
      }

      const session = await response.json();
      router.push(`/candidate/interview/${session.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setStarting(false);
    }
  };

  return (
    <CandidatePage
      title="QCM et entretien"
      description="Évaluez vos compétences avant votre entretien avec un responsable."
    >
      <div className="mx-auto max-w-5xl space-y-6">
        <section className="sc-hero px-6 py-8 sm:px-10">
          <div className="relative grid items-center gap-6 md:grid-cols-[minmax(0,1fr)_auto]">
            <div>
              <span className="sc-glass inline-flex rounded-full px-3 py-1 text-[11px] font-semibold tracking-wide">
                Entretien d&apos;évaluation
              </span>
              <h2 className="mt-4 text-2xl font-bold tracking-tight sm:text-3xl">
                Prêt pour votre entretien intelligent ?
              </h2>
              <p className="mt-3 max-w-xl text-sm leading-6 text-violet-100/90">
                Vous allez répondre à une série de questions d&apos;évaluation. Prenez le temps de
                bien répondre à chaque question : vous ne pourrez pas passer une question sans y répondre.
              </p>
            </div>
            <button
              onClick={startInterview}
              disabled={starting}
              className="sc-btn-light rounded-full px-7 py-3.5 text-base font-semibold disabled:cursor-not-allowed disabled:opacity-60"
            >
              {starting ? "Démarrage..." : "Commencer l'entretien"}
            </button>
          </div>
        </section>

        {error && (
          <div role="alert" className="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm font-medium text-rose-700">
            {error}
          </div>
        )}

        <section className="grid gap-4 sm:grid-cols-3" aria-label="Déroulement">
          {[
            { n: "1", t: "Questions", d: "Des questions adaptées : QCM, réponses courtes ou libres.", c: "bg-violet-100 text-violet-700" },
            { n: "2", t: "Vos réponses", d: "Votre progression est enregistrée à chaque réponse.", c: "bg-sky-100 text-sky-700" },
            { n: "3", t: "Rapport", d: "Un responsable évalue vos réponses et un rapport de compétences est généré.", c: "bg-emerald-100 text-emerald-700" },
          ].map((step) => (
            <div key={step.n} className="sc-card p-5">
              <span className={`flex h-10 w-10 items-center justify-center rounded-2xl text-sm font-bold ${step.c}`}>
                {step.n}
              </span>
              <h3 className="mt-4 text-sm font-semibold text-[#1c1838]">{step.t}</h3>
              <p className="mt-1 text-sm leading-6 text-slate-500">{step.d}</p>
            </div>
          ))}
        </section>
      </div>
    </CandidatePage>
  );
}
