
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { useAuth } from "@/lib/AuthContext";
import {
  ApiError,
  CandidateConversation,
  getGuestSession,
  getMyConversations,
} from "@/lib/api";
import { claimGuestSessionForCandidate } from "@/lib/guestSession";

type ClaimState =
  | "checking"
  | "none"
  | "needs-consent"
  | "claiming"
  | "claimed"
  | "empty"
  | "expired"
  | "error";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
      }).format(date);
}

export default function CandidateDashboardPage() {
  const { token, user } = useAuth();

  const [conversations, setConversations] =
    useState<CandidateConversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [listOwnerToken, setListOwnerToken] = useState<string | null>(null);
  const [claimState, setClaimState] = useState<ClaimState>("checking");
  const [claimError, setClaimError] = useState("");

  useEffect(() => {
    let active = true;

    const loadData = async () => {
      if (!token) return;

      try {
        const data = await getMyConversations(token);
        if (active) setConversations(data);
      } catch (error) {
        if (active) {
          setListError(
            error instanceof Error
              ? error.message
              : "Impossible de charger vos conversations."
          );
        }
      } finally {
        if (active) {
          setListOwnerToken(token);
          setLoading(false);
        }
      }

      try {
        const claimedKey =
          user?.id === undefined
            ? null
            : `candidate_claimed_session_${user.id}`;

        const claimed = JSON.parse(
          (claimedKey && localStorage.getItem(claimedKey)) || "null"
        ) as
          | { sessionId?: string; guestToken?: string; candidateId?: number }
          | null;

        if (
          claimed?.sessionId &&
          claimed.guestToken &&
          claimed.candidateId === user?.id
        ) {
          if (active) setClaimState("claimed");
          return;
        }
      } catch {
        if (user?.id !== undefined) {
          localStorage.removeItem(
            `candidate_claimed_session_${user.id}`
          );
        }
      }

      const sessionId = localStorage.getItem("guest_session_id");
      const guestToken = localStorage.getItem("guest_token");

      if (!sessionId || !guestToken) {
        if (active) setClaimState("none");
        return;
      }

      try {
        const session = await getGuestSession(sessionId, guestToken);
        if (active) {
          setClaimState(
            session.status === "claimed" ? "claimed" : "needs-consent"
          );
        }
      } catch (error) {
        if (active) {
          setClaimState(
            error instanceof ApiError && error.status === 401
              ? "expired"
              : "error"
          );
        }
      }
    };

    void loadData();

    return () => {
      active = false;
    };
  }, [token, user?.id]);

  const currentConversations =
    listOwnerToken === token ? conversations : [];

  const currentListLoading =
    loading || listOwnerToken !== token;

  const currentListError =
    listOwnerToken === token ? listError : "";

  const claimConversation = async () => {
    if (!token || user?.id === undefined) return;

    const sessionId = localStorage.getItem("guest_session_id");
    const guestToken = localStorage.getItem("guest_token");

    if (!sessionId || !guestToken) {
      setClaimState("none");
      return;
    }

    setClaimState("claiming");
    setClaimError("");

    try {
      const result = await claimGuestSessionForCandidate(
        sessionId,
        guestToken,
        token,
        user.id,
      );

      if (result.status === "empty") {
        setClaimState("empty");
        return;
      }

      setClaimState("claimed");
    } catch (error) {
      setClaimError(
        error instanceof Error
          ? error.message
          : "Impossible de rattacher cette conversation."
      );
      setClaimState("error");
    }
  };

  const declineConversation = () => {
    localStorage.removeItem("guest_session_id");
    localStorage.removeItem("guest_token");

    if (user?.id !== undefined) {
      localStorage.removeItem(
        `candidate_claimed_session_${user.id}`
      );
    }

    setClaimState("none");
  };

  return (
    <CandidatePage
      title="Espace candidat"
      description="Retrouvez vos conversations et accédez aux services disponibles."
    >
      <div className="space-y-7">

        {/* Welcome banner - Soft Premium Design */}
        <section className="relative mb-6 overflow-hidden rounded-2xl border border-blue-100/80 bg-gradient-to-r from-[#EEF4FF] via-[#F1F2FF] to-[#F5F0FF] px-6 py-6 shadow-sm sm:px-8 sm:py-7">

          <div className="pointer-events-none absolute -right-12 -top-16 h-48 w-48 rounded-full bg-indigo-200/20 blur-3xl" />

          <div className="relative flex items-center justify-between gap-5">

            <div className="max-w-2xl">

              <span className="inline-flex items-center gap-2 rounded-full border border-blue-200/70 bg-white/70 px-3 py-1 text-[10px] font-semibold tracking-wider text-blue-700">
                <span className="h-1.5 w-1.5 rounded-full bg-blue-500" />
                SMARTCAMPUS AI
              </span>

              <h1 className="mt-3 text-xl font-semibold tracking-tight text-[#243B70] sm:text-2xl">
                Bienvenue dans votre espace candidat
              </h1>

              <p className="mt-2 max-w-xl text-sm leading-6 text-slate-600">
                Retrouvez vos échanges, poursuivez vos conversations et
                accédez facilement à vos services académiques.
              </p>

            </div>

            <div className="hidden h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white bg-white/80 text-indigo-600 shadow-sm sm:flex">
              <WorkspaceIcon name="assistant" className="h-7 w-7" />
            </div>

          </div>
        </section>

        {/* Main overview cards */}
        <section className="grid gap-5 lg:grid-cols-2">

          {/* Conversations statistic */}
          <article className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-md sm:p-7">
            <div className="flex items-center justify-between">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
                <WorkspaceIcon name="conversations" />
              </div>

              <span className="rounded-full bg-violet-50 px-3 py-1 text-xs font-medium text-violet-700">
                Votre activité
              </span>
            </div>

            <p className="mt-6 text-sm font-medium text-slate-500">
              Conversations enregistrées
            </p>

            {currentListLoading ? (
              <p className="mt-2 text-sm text-slate-500" role="status">
                Chargement…
              </p>
            ) : currentListError ? (
              <p className="mt-2 text-sm text-rose-700" role="alert">
                {currentListError}
              </p>
            ) : (
              <p className="mt-1 text-4xl font-semibold tracking-tight text-slate-900">
                {currentConversations.length}
              </p>
            )}

            <Link
              href="/candidate/conversations"
              className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-blue-700 transition hover:text-indigo-700"
            >
              Consulter l’historique
              <span aria-hidden="true">→</span>
            </Link>
          </article>

          {/* Assistant card */}
          <article className="rounded-2xl border border-blue-100 bg-gradient-to-br from-blue-50/80 to-indigo-50/70 p-6 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-md sm:p-7">
            <div className="flex items-center justify-between">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-sky-700 shadow-sm">
                <WorkspaceIcon name="assistant" />
              </div>

              <span className="rounded-full border border-blue-100 bg-white/80 px-3 py-1 text-xs font-medium text-blue-700">
                Assistant IA
              </span>
            </div>

            <h2 className="mt-6 text-lg font-semibold text-slate-900">
              Assistant d’orientation
            </h2>

            <p className="mt-2 max-w-md text-sm leading-6 text-slate-600">
              Posez vos questions et retrouvez vos échanges enregistrés.
              Votre assistant vous accompagne dans votre parcours.
            </p>

            <Link
              href="/candidate/chat"
              className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-blue-700 transition hover:text-indigo-700"
            >
              Ouvrir l’assistant
              <span aria-hidden="true">→</span>
            </Link>
          </article>
        </section>

        {/* Recent conversations */}
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-col justify-between gap-3 border-b border-slate-100 px-6 py-5 sm:flex-row sm:items-center sm:px-7">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Conversations récentes
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Retrouvez facilement vos derniers échanges.
              </p>
            </div>

            <Link
              href="/candidate/conversations"
              className="inline-flex items-center gap-1 text-sm font-semibold text-blue-700 hover:text-indigo-700"
            >
              Tout afficher →
            </Link>
          </div>

          <div className="px-6 py-2 sm:px-7">
            {currentListLoading ? (
              <p className="py-6 text-sm text-slate-500" role="status">
                Chargement de votre historique…
              </p>
            ) : currentListError ? (
              <p className="py-6 text-sm text-rose-700" role="alert">
                {currentListError}
              </p>
            ) : currentConversations.length === 0 ? (
              <div className="py-10 text-center">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-50 text-slate-400">
                  <WorkspaceIcon name="conversations" />
                </div>
                <h3 className="mt-4 text-sm font-semibold text-slate-800">
                  Aucune conversation pour le moment
                </h3>
                <p className="mt-2 text-sm text-slate-500">
                  Vos prochaines conversations apparaîtront ici.
                </p>
                <Link
                  href="/candidate/chat"
                  className="mt-4 inline-flex text-sm font-semibold text-blue-700 hover:text-indigo-700"
                >
                  Commencer une conversation →
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {currentConversations.slice(0, 3).map((conversation) => (
                  <li
                    key={conversation.id}
                    className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
                        <WorkspaceIcon name="conversations" />
                      </div>

                      <div className="min-w-0">
                        <Link
                          href={`/candidate/conversations/${encodeURIComponent(conversation.id)}`}
                          className="block truncate text-sm font-semibold text-slate-800 transition hover:text-blue-700"
                        >
                          {conversation.title || "Conversation sans titre"}
                        </Link>
                        <p className="mt-1 text-xs text-slate-400">
                          Conversation enregistrée
                        </p>
                      </div>
                    </div>

                    <time
                      dateTime={conversation.updated_at}
                      className="shrink-0 text-xs text-slate-500 sm:text-right"
                    >
                      Mise à jour le {formatDate(conversation.updated_at)}
                    </time>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        {/* Visitor session */}
        {claimState !== "checking" && claimState !== "none" && (
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            {claimState === "needs-consent" && (
              <div className="flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:justify-between sm:p-7">
                <div className="flex items-start gap-4">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                    <WorkspaceIcon name="lock" />
                  </div>

                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      Rattacher une conversation visiteur
                    </h2>
                    <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
                      Une session visiteur est disponible dans ce navigateur.
                      Avec votre accord explicite, sa conversation sera ajoutée
                      à votre historique.
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 flex-wrap gap-2">
                  <button
                    onClick={claimConversation}
                    type="button"
                    className="candidate-primary-button rounded-xl px-4 py-2.5 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
                  >
                    Je consens et je rattache
                  </button>

                  <button
                    onClick={declineConversation}
                    type="button"
                    className="candidate-secondary-button rounded-xl px-4 py-2.5 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
                  >
                    Ne pas rattacher
                  </button>
                </div>
              </div>
            )}

            {claimState === "claiming" && (
              <p role="status" className="p-6 text-sm text-slate-600">
                Rattachement en cours…
              </p>
            )}

            {claimState === "claimed" && (
              <div className="flex items-start gap-3 bg-teal-50/70 p-5 sm:p-6">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-teal-700 shadow-sm">
                  ✓
                </span>
                <div>
                  <h2 className="text-sm font-semibold text-teal-900">
                    Session visiteur rattachée
                  </h2>
                  <p className="mt-1 text-sm leading-6 text-teal-800">
                    Vous pouvez continuer votre échange depuis l’assistant.
                  </p>
                </div>
              </div>
            )}

            {claimState === "empty" && (
              <div className="p-6">
                <h2 className="text-sm font-semibold text-slate-900">
                  Aucune conversation à rattacher
                </h2>
                <p className="mt-1 text-sm leading-6 text-slate-600">
                  Votre session visiteur est conservée. Envoyez un premier
                  message dans le chat, puis revenez ici pour demander son
                  rattachement.
                </p>
                <Link
                  href="/"
                  className="mt-3 inline-flex text-sm font-semibold text-blue-700 hover:text-indigo-700"
                >
                  Continuer dans le chat visiteur →
                </Link>
              </div>
            )}

            {claimState === "expired" && (
              <p className="p-6 text-sm text-slate-600">
                La session visiteur enregistrée n’est plus valide.
                Elle n’a pas été rattachée.
              </p>
            )}

            {claimState === "error" && (
              <p role="alert" className="p-6 text-sm text-rose-700">
                {claimError ||
                  "Impossible de vérifier ou rattacher cette session."}
              </p>
            )}
          </section>
        )}
      </div>
    </CandidatePage>
  );
}
