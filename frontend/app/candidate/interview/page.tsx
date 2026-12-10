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
    <CandidatePage title="Entretien" description="Commencez votre entretien d'évaluation">
      <div className="max-w-2xl mx-auto space-y-8">
        <div className="bg-white rounded-2xl border border-slate-200 p-8 shadow-sm">
          <div className="text-center space-y-6">
            <div className="flex justify-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-blue-50 text-blue-700">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="w-8 h-8">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
              </div>
            </div>

            <div>
              <h2 className="text-2xl font-semibold text-slate-900 mb-4">
                Entretien d&apos;évaluation
              </h2>
              <p className="text-slate-600 leading-6">
                Vous allez participer à un entretien structuré composé de questions d&apos;évaluation.
                Prenez le temps de bien répondre à chaque question.
                Vous ne pourrez pas passer une question sans y répondre.
              </p>
            </div>

            {error && (
              <div className="bg-rose-50 text-rose-700 p-4 rounded-xl border border-rose-100">
                <p className="text-sm font-medium">{error}</p>
              </div>
            )}

            <button
              onClick={startInterview}
              disabled={starting}
              className="candidate-primary-button rounded-xl px-8 py-4 text-base font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {starting ? "Démarrage..." : "Commencer l'entretien"}
            </button>
          </div>
        </div>
      </div>
    </CandidatePage>
  );
}
