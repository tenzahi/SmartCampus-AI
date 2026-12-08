"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, ClipboardCheck, Clock, Sparkles } from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import {
  InterviewSession,
  listInterviewSessions,
  startInterviewSession,
} from "@/lib/interviewApi";

export default function CandidateQcmPage() {
  const { token } = useAuth();
  const router = useRouter();
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    let active = true;
    listInterviewSessions(token)
      .then((data) => {
        if (active) setSessions(data);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 404) {
          setError(
            "Le service d'entretien intelligent (SA-78/SA-79) n'est pas encore déployé sur le serveur."
          );
        } else {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de charger vos évaluations."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  async function handleStart() {
    if (!token || starting) return;
    setError("");
    setStarting(true);
    try {
      const session = await startInterviewSession(null, token);
      router.push(`/candidate/qcm/${session.id}`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError(
          "Impossible de démarrer : les endpoints backend d'entretien (/api/interviews/sessions) ne sont pas encore disponibles."
        );
      } else {
        setError(
          err instanceof Error
            ? err.message
            : "Erreur lors du démarrage de l'entretien."
        );
      }
    } finally {
      setStarting(false);
    }
  }

  return (
    <CandidatePage
      title="Entretien intelligent"
      description="Évaluez vos compétences et découvrez votre niveau grâce à un entretien personnalisé."
    >
      <div className="space-y-6">
        {error && (
          <div
            role="alert"
            className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
          >
            {error}
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                <Sparkles className="h-6 w-6" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  Évaluation adaptative de vos compétences
                </h2>
                <p className="mt-1 max-w-2xl text-sm text-slate-600">
                  Répondez successivement aux questions (QCM, réponses courtes ou
                  libres). Votre progression est enregistrée automatiquement et
                  un rapport détaillé est généré à la fin de l&apos;entretien.
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={handleStart}
              disabled={starting}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {starting ? "Démarrage..." : "Commencer l'entretien"}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-indigo-600" aria-hidden="true" />
            <h2 className="text-base font-semibold text-slate-900">
              Mes évaluations
            </h2>
          </div>

          {loading ? (
            <p className="text-sm text-slate-500">Chargement en cours...</p>
          ) : sessions.length === 0 ? (
            <p className="text-sm text-slate-500">
              Aucun entretien démarré pour le moment.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {sessions.map((s) => (
                <li
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                >
                  <div>
                    <p className="font-medium text-slate-900">
                      {s.programme_name || `Entretien #${s.id}`}
                    </p>
                    <p className="text-xs text-slate-500">
                      Démarré le{" "}
                      {new Date(s.started_at).toLocaleString("fr-FR")}
                      {s.total_questions
                        ? ` • ${s.total_questions} questions`
                        : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        s.status === "completed"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {s.status === "completed" ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Terminé
                        </>
                      ) : (
                        <>
                          <Clock className="h-3.5 w-3.5" />
                          En cours
                        </>
                      )}
                    </span>
                    <Link
                      href={
                        s.status === "completed"
                          ? `/candidate/qcm/${s.id}/report`
                          : `/candidate/qcm/${s.id}`
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {s.status === "completed"
                        ? "Voir le rapport"
                        : "Reprendre"}
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </CandidatePage>
  );
}
