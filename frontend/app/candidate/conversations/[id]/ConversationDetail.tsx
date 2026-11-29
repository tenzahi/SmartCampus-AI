
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { useAuth } from "@/lib/AuthContext";
import {
  CandidateConversationDetail as ConversationDetail,
  getMyConversation,
} from "@/lib/api";

export default function CandidateConversationDetail({
  id,
}: {
  id: string;
}) {
  const { token, user } = useAuth();

  const [result, setResult] = useState<{
    key: string;
    conversation?: ConversationDetail;
    error?: string;
  } | null>(null);

  // Récupération du nom du candidat connecté
  const authUser = user as unknown as Record<string, unknown> | null;

  const fullName =
    [
      authUser?.first_name,
      authUser?.last_name,
    ]
      .filter(
        (part): part is string =>
          typeof part === "string" && part.trim().length > 0
      )
      .join(" ") ||
    (typeof authUser?.full_name === "string"
      ? authUser.full_name
      : "") ||
    (typeof authUser?.name === "string"
      ? authUser.name
      : "");

  const userInitials =
    fullName
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .map((part) => part[0])
      .join("")
      .slice(0, 2)
      .toUpperCase() || "VO";

  const requestKey = token ? `${token}:${id}` : "";

  useEffect(() => {
    let active = true;

    if (!token || !id) return;

    getMyConversation(id, token)
      .then((data) => {
        if (active) {
          setResult({
            key: `${token}:${id}`,
            conversation: data,
          });
        }
      })
      .catch((cause: unknown) => {
        if (active) {
          setResult({
            key: `${token}:${id}`,
            error:
              cause instanceof Error
                ? cause.message
                : "Conversation introuvable.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, [id, token]);

  const currentResult =
    result?.key === requestKey ? result : null;

  const visibleMessages =
    currentResult?.conversation?.messages.filter(
      (message) =>
        message.role === "user" ||
        message.role === "assistant"
    ) ?? [];

  return (
    <CandidatePage
      title="Détail de la conversation"
      description="Consultez et retrouvez facilement vos échanges avec l’assistant."
    >
      <div className="mx-auto max-w-6xl space-y-6">

        {/* Back navigation */}
        <div>
          <Link
            href="/candidate/conversations"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-600 shadow-sm transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700"
          >
            <span className="text-lg">←</span>
            Retour à l’historique
          </Link>
        </div>

        {/* Loading state */}
        {!currentResult && (
          <section
            className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm"
            role="status"
          >
            <div className="flex items-center gap-4">
              <div className="h-12 w-12 animate-pulse rounded-2xl bg-blue-100" />
              <div className="flex-1 space-y-2">
                <div className="h-4 w-48 animate-pulse rounded bg-slate-200" />
                <div className="h-3 w-32 animate-pulse rounded bg-slate-100" />
              </div>
            </div>

            <p className="mt-8 text-sm text-slate-500">
              Chargement de votre conversation…
            </p>
          </section>
        )}

        {/* Error state */}
        {currentResult?.error && (
          <section
            role="alert"
            className="rounded-3xl border border-rose-200 bg-white p-7 shadow-sm"
          >
            <div className="flex items-start gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-rose-50 text-xl text-rose-600">
                !
              </div>

              <div>
                <h2 className="font-semibold text-slate-900">
                  Impossible de charger la conversation
                </h2>

                <p className="mt-2 text-sm leading-6 text-rose-700">
                  {currentResult.error}
                </p>

                <p className="mt-2 text-sm leading-6 text-slate-500">
                  Vous ne pouvez consulter que les conversations
                  associées à votre compte.
                </p>
              </div>
            </div>
          </section>
        )}

        {/* Conversation content */}
        {currentResult?.conversation && (
          <>
            {/* Conversation header */}
            <section className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-[#172554] via-[#3730A3] to-[#6366F1] p-6 text-white shadow-lg sm:p-8">
              <div className="pointer-events-none absolute -right-16 -top-20 h-64 w-64 rounded-full border border-white/10" />
              <div className="pointer-events-none absolute -right-10 -top-10 h-48 w-48 rounded-full bg-white/10 blur-3xl" />

              <div className="relative z-10 flex flex-col justify-between gap-5 sm:flex-row sm:items-center">
                <div className="flex min-w-0 items-center gap-4">
                  <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/20 bg-white/10 text-white backdrop-blur">
                    <WorkspaceIcon name="assistant" />
                  </div>

                  <div className="min-w-0">
                    <p className="text-xs font-medium uppercase tracking-widest text-blue-200">
                      Historique des échanges
                    </p>

                    <h1 className="mt-2 break-words text-xl font-semibold tracking-tight sm:text-2xl">
                      {currentResult.conversation.title ||
                        "Conversation sans titre"}
                    </h1>

                    <p className="mt-1 text-sm text-blue-100">
                      {visibleMessages.length} message(s)
                    </p>
                  </div>
                </div>

                <span className="inline-flex w-fit shrink-0 items-center gap-2 rounded-full border border-emerald-200/20 bg-emerald-400/15 px-4 py-2 text-xs font-medium text-emerald-100">
                  <span className="h-2 w-2 rounded-full bg-emerald-300" />
                  Conversation enregistrée
                </span>
              </div>
            </section>

            {/* Messages panel */}
            <section className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">

              {/* Panel header */}
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-5 sm:px-7">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Messages
                  </h2>
                  <p className="mt-1 text-xs text-slate-500">
                    Historique de votre échange avec l’assistant
                  </p>
                </div>

                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                  <WorkspaceIcon name="conversations" />
                </div>
              </div>

              {/* Empty state */}
              {visibleMessages.length === 0 ? (
                <div className="px-6 py-16 text-center">
                  <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-slate-50 text-slate-400">
                    <WorkspaceIcon name="conversations" />
                  </div>

                  <h3 className="mt-5 font-semibold text-slate-800">
                    Aucun message disponible
                  </h3>

                  <p className="mt-2 text-sm text-slate-500">
                    Cette conversation ne contient pas encore de messages.
                  </p>
                </div>
              ) : (
                <ol
                  aria-label="Messages de la conversation"
                  className="space-y-7 bg-gradient-to-b from-slate-50/70 to-white px-4 py-7 sm:px-8 sm:py-9"
                >
                  {visibleMessages.map((message) => {
                    const isUser = message.role === "user";

                    return (
                      <li
                        key={message.id}
                        className={`flex items-start gap-3 ${
                          isUser ? "flex-row-reverse" : "flex-row"
                        }`}
                      >
                        {/* Avatar */}
                        <div
                          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-xs font-bold shadow-sm ${
                            isUser
                              ? "bg-gradient-to-br from-blue-600 to-indigo-600 text-white"
                              : "border border-violet-100 bg-violet-50 text-violet-700"
                          }`}
                          aria-label={
                            isUser ? "Avatar du candidat" : "Avatar de l’assistant"
                          }
                        >
                          {isUser ? userInitials : "AI"}
                        </div>

                        {/* Message */}
                        <div
                          className={`min-w-0 max-w-[85%] sm:max-w-[75%] ${
                            isUser ? "text-right" : "text-left"
                          }`}
                        >
                          <p
                            className={`mb-2 text-xs font-semibold ${
                              isUser
                                ? "text-blue-700"
                                : "text-violet-700"
                            }`}
                          >
                            {isUser
                              ? fullName || "Vous"
                              : "Assistant SmartCampus"}
                          </p>

                          <div
                            className={`inline-block rounded-2xl px-4 py-3.5 text-left shadow-sm ${
                              isUser
                                ? "rounded-tr-sm bg-gradient-to-br from-blue-700 to-indigo-600 text-white"
                                : "rounded-tl-sm border border-violet-100 bg-white text-slate-700"
                            }`}
                          >
                            <p className="whitespace-pre-wrap break-words text-sm leading-7">
                              {message.content}
                            </p>
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}

              {/* Bottom information */}
              <div className="border-t border-slate-100 bg-white px-5 py-4 sm:px-7">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  Historique sauvegardé et associé à votre compte.
                </div>
              </div>
            </section>
          </>
        )}
      </div>
    </CandidatePage>
  );
}
