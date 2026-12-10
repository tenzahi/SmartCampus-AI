"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/AuthContext";
import CandidatePage from "@/components/CandidatePage";
import { useRouter, useParams } from "next/navigation";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Question = {
  id: number;
  text: string;
  category: string | null;
  type: string | null;
  score_weight: number;
};

type Session = {
  id: number;
  candidate_id: number;
  status: string;
  current_question_index: number;
  total_questions: number;
  current_question: Question | null;
};

export default function InterviewSessionPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-[16rem] items-center justify-center">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      }
    >
      <InterviewSessionContent />
    </Suspense>
  );
}

function InterviewSessionContent() {
  const { token, isLoading } = useAuth();
  const router = useRouter();
  const params = useParams();
  const sessionId = params.sessionId as string;

  const [session, setSession] = useState<Session | null>(null);
  const [answer, setAnswer] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const loadSession = useCallback(async () => {
    try {
      setLoading(true);
      const response = await fetch(`${API_URL}/api/interview/session/${sessionId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors du chargement");
      }
      const data = await response.json();
      setSession(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setLoading(false);
    }
  }, [token, sessionId]);

  useEffect(() => {
    if (!token || !sessionId) return;
    // Loading is asynchronous; the state updates occur after the request resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadSession();
  }, [loadSession, token, sessionId]);

  const submitAnswer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session?.current_question || !answer.trim()) return;

    setSubmitting(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/interview/session/${sessionId}/answers`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          question_id: session.current_question.id,
          answer_text: answer.trim(),
        }),
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || err.detail || "Erreur lors de l'envoi");
      }

      const result = await response.json();
      setSession(result.session);
      setAnswer("");

      if (result.session.status === "completed") {
        router.push("/candidate/interview/complete");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSubmitting(false);
    }
  };

  if (isLoading || loading) {
    return (
      <CandidatePage title="Entretien" description="Chargement...">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
        </div>
      </CandidatePage>
    );
  }

  if (error && !session) {
    return (
      <CandidatePage title="Entretien" description="Erreur">
        <div className="text-center py-12">
          <p className="text-rose-700 mb-4">{error}</p>
          <button onClick={() => router.push("/candidate/interview")} className="candidate-primary-button rounded-xl px-6 py-3 text-sm font-semibold">
            Retour
          </button>
        </div>
      </CandidatePage>
    );
  }

  if (session?.status === "completed") {
    return (
      <CandidatePage title="Entretien terminé" description="Merci pour vos réponses">
        <div className="text-center py-12">
          <p className="text-emerald-700 mb-4">Votre entretien est terminé !</p>
          <button onClick={() => router.push("/candidate/dashboard")} className="candidate-primary-button rounded-xl px-6 py-3 text-sm font-semibold">
            Retour au tableau de bord
          </button>
        </div>
      </CandidatePage>
    );
  }

  return (
    <CandidatePage title="Entretien" description="Répondez aux questions">
      <div className="max-w-3xl mx-auto space-y-6">
        {session && (
          <>
            <div className="bg-blue-50 rounded-xl p-4">
              <div className="flex justify-between items-center">
                <span className="text-sm font-medium text-blue-900">
                  Question {session.current_question_index + 1} sur {session.total_questions}
                </span>
                <div className="w-32 bg-blue-200 rounded-full h-2">
                  <div
                    className="bg-blue-600 h-2 rounded-full"
                    style={{ width: `${((session.current_question_index + 1) / session.total_questions) * 100}%` }}
                  />
                </div>
              </div>
            </div>

            {session.current_question && (
              <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
                <div className="space-y-6">
                  <div>
                    <h3 className="text-lg font-semibold text-slate-900 mb-2">
                      {session.current_question.text}
                    </h3>
                    {session.current_question.category && (
                      <span className="inline-block px-2 py-1 text-xs bg-slate-100 text-slate-600 rounded-full">
                        {session.current_question.category}
                      </span>
                    )}
                  </div>

                  <form onSubmit={submitAnswer} className="space-y-4">
                    {error && (
                      <div className="bg-rose-50 text-rose-700 p-3 rounded-xl border border-rose-100 text-sm">
                        {error}
                      </div>
                    )}
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-2">
                        Votre réponse
                      </label>
                      <textarea
                        value={answer}
                        onChange={(e) => setAnswer(e.target.value)}
                        required
                        rows={6}
                        className="w-full rounded-xl border border-slate-200 bg-white py-3 px-4 text-sm focus:border-blue-500 focus:outline-none focus:ring-4 focus:ring-blue-500/10"
                        placeholder="Tapez votre réponse ici..."
                      />
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={submitting || !answer.trim()}
                        className="candidate-primary-button rounded-xl px-6 py-3 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {submitting ? "Envoi..." : "Répondre et continuer"}
                      </button>
                    </div>
                  </form>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </CandidatePage>
  );
}
