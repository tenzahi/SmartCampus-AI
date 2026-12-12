"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Suspense, use, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2 } from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";
import {
  getInterviewSession,
  InterviewAnswerValue,
  InterviewSessionDetail,
  saveInterviewAnswer,
  submitInterviewSession,
} from "@/lib/interviewApi";

function InterviewSessionContent({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  const { sessionId: rawId } = use(params);
  const sessionId = Number(rawId);
  const { token } = useAuth();
  const router = useRouter();

  const [session, setSession] = useState<InterviewSessionDetail | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<number, InterviewAnswerValue>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [confirmSubmit, setConfirmSubmit] = useState(false);
  const [error, setError] = useState("");

  const isInvalidId = !Number.isInteger(sessionId) || sessionId < 1;

  useEffect(() => {
    if (!token || isInvalidId) return;
    let active = true;
    getInterviewSession(sessionId, token)
      .then((data) => {
        if (!active) return;
        if (data.status === "completed") {
          router.replace(`/candidate/qcm/${sessionId}/report`);
          return;
        }
        setSession(data);
        setAnswers(data.answers ?? {});
        setCurrentIndex(
          Math.min(
            data.current_index ?? 0,
            Math.max(0, data.questions.length - 1)
          )
        );
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de charger la session d'entretien."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId, token, router]);

  const questions = session?.questions ?? [];
  const currentQuestion = questions[currentIndex];
  const progress =
    questions.length > 0
      ? Math.round(((currentIndex + 1) / questions.length) * 100)
      : 0;

  async function persistCurrentAnswer(nextIndex: number) {
    if (!token || !session || !currentQuestion) return;
    const currentAnswer = answers[currentQuestion.id];
    if (!currentAnswer) {
      setCurrentIndex(nextIndex);
      return;
    }
    setSaving(true);
    setError("");
    try {
      await saveInterviewAnswer(
        session.id,
        {
          question_id: currentQuestion.id,
          answer: currentAnswer,
          current_index: nextIndex,
        },
        token
      );
      setCurrentIndex(nextIndex);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Erreur lors de l'enregistrement de la réponse."
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleFinalSubmit() {
    if (!token || !session || saving) return;
    setSaving(true);
    setError("");
    try {
      if (currentQuestion && answers[currentQuestion.id]) {
        await saveInterviewAnswer(
          session.id,
          {
            question_id: currentQuestion.id,
            answer: answers[currentQuestion.id],
            current_index: currentIndex,
          },
          token
        );
      }
      await submitInterviewSession(session.id, token);
      router.push(`/candidate/qcm/${session.id}/report`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Erreur lors de la soumission finale."
      );
    } finally {
      setSaving(false);
    }
  }

  function toggleOption(questionId: number, optionId: string, multiple: boolean) {
    setAnswers((prev) => {
      const existing = prev[questionId]?.selected_option_ids ?? [];
      const next = multiple
        ? existing.includes(optionId)
          ? existing.filter((id) => id !== optionId)
          : [...existing, optionId]
        : [optionId];
      return { ...prev, [questionId]: { selected_option_ids: next } };
    });
  }

  return (
    <CandidatePage
      title="Entretien intelligent"
      description="Répondez successivement aux questions pour évaluer vos compétences."
    >
      <div className="space-y-6">
        <Link
          href="/candidate/qcm"
          className="inline-flex items-center gap-2 text-sm font-medium text-indigo-700 hover:text-indigo-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Retour aux entretiens
        </Link>

        {loading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            Chargement des questions...
          </div>
        )}

        {!loading && error && (
          <div
            role="alert"
            className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        {!loading && session && currentQuestion && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-6">
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>
                  Question {currentIndex + 1} sur {questions.length}
                </span>
                {currentQuestion.difficulty && (
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-indigo-700">
                    Niveau : {currentQuestion.difficulty}
                  </span>
                )}
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-indigo-600 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>

            <h2 className="text-lg font-semibold text-slate-900">
              {currentQuestion.prompt}
            </h2>

            {(currentQuestion.question_type === "single_choice" ||
              currentQuestion.question_type === "multiple_choice") && (
              <div className="space-y-2.5">
                {(currentQuestion.options ?? []).map((opt) => {
                  const selected = (
                    answers[currentQuestion.id]?.selected_option_ids ?? []
                  ).includes(opt.id);
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() =>
                        toggleOption(
                          currentQuestion.id,
                          opt.id,
                          currentQuestion.question_type === "multiple_choice"
                        )
                      }
                      className={`flex w-full items-center justify-between rounded-xl border p-3.5 text-left text-sm transition ${
                        selected
                          ? "border-indigo-600 bg-indigo-50 font-medium text-indigo-900"
                          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      <span>{opt.label}</span>
                      {selected && (
                        <CheckCircle2 className="h-4 w-4 text-indigo-600" />
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            {currentQuestion.question_type === "short_text" && (
              <input
                type="text"
                value={answers[currentQuestion.id]?.text ?? ""}
                onChange={(e) =>
                  setAnswers((prev) => ({
                    ...prev,
                    [currentQuestion.id]: { text: e.target.value },
                  }))
                }
                placeholder="Votre réponse courte..."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900"
              />
            )}

            {currentQuestion.question_type === "free_text" && (
              <textarea
                rows={5}
                value={answers[currentQuestion.id]?.text ?? ""}
                onChange={(e) =>
                  setAnswers((prev) => ({
                    ...prev,
                    [currentQuestion.id]: { text: e.target.value },
                  }))
                }
                placeholder="Rédigez votre réponse détaillée..."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900"
              />
            )}

            {confirmSubmit && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 space-y-3">
                <p className="font-medium">
                  Confirmez-vous la soumission finale de votre entretien ? Vous
                  ne pourrez plus modifier vos réponses.
                </p>
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={handleFinalSubmit}
                    disabled={saving}
                    className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    {saving ? "Soumission..." : "Confirmer et terminer"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmSubmit(false)}
                    disabled={saving}
                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700"
                  >
                    Annuler
                  </button>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <button
                type="button"
                onClick={() => persistCurrentAnswer(Math.max(0, currentIndex - 1))}
                disabled={currentIndex === 0 || saving}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <ArrowLeft className="h-4 w-4" />
                Précédent
              </button>

              {currentIndex < questions.length - 1 ? (
                <button
                  type="button"
                  onClick={() =>
                    persistCurrentAnswer(
                      Math.min(questions.length - 1, currentIndex + 1)
                    )
                  }
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  Suivant
                  <ArrowRight className="h-4 w-4" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmSubmit(true)}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  Terminer l&apos;entretien
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </CandidatePage>
  );
}

export default function CandidateInterviewSessionPage({
  params,
}: {
  params: Promise<{ sessionId: string }>;
}) {
  return (
    <Suspense
      fallback={
        <CandidatePage
      title="Entretien intelligent"
      description="Répondez successivement aux questions pour évaluer vos compétences."
    >
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
            Chargement de l&apos;entretien...
          </div>
        </CandidatePage>
      }
    >
      <InterviewSessionContent params={params} />
    </Suspense>
  );
}
