
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { useAuth } from "@/lib/AuthContext";
import {
  CandidateConversation,
  getMyConversations,
} from "@/lib/api";

function formatDate(value: string) {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}

export default function CandidateConversationsPage() {
  const { token } = useAuth();

  const [result, setResult] = useState<{
    token: string;
    conversations?: CandidateConversation[];
    error?: string;
  } | null>(null);

  useEffect(() => {
    let active = true;

    if (!token) return;

    getMyConversations(token)
      .then((data) => {
        if (active) {
          setResult({
            token,
            conversations: data,
          });
        }
      })
      .catch((cause: unknown) => {
        if (active) {
          setResult({
            token,
            error:
              cause instanceof Error
                ? cause.message
                : "Impossible de charger l’historique.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, [token]);

  const currentResult =
    token && result?.token === token ? result : null;

  const conversations = currentResult?.conversations ?? [];
  const hasConversations = conversations.length > 0;

  return (
    <CandidatePage
      title="Mes conversations"
      description="Retrouvez et consultez facilement vos échanges avec SmartCampus AI."
    >
      <div className="mx-auto w-full max-w-6xl space-y-6 pb-8">

        {/* Bannière Premium Champagne */}
        <section className="relative overflow-hidden rounded-2xl border border-orange-100 bg-gradient-to-r from-[#FFF5EB] via-[#FFF1EE] to-[#FCEEF1] px-6 py-6 shadow-sm sm:px-8 sm:py-7">

          <div className="pointer-events-none absolute -right-12 -top-16 h-48 w-48 rounded-full bg-orange-200/30 blur-3xl" />

          <div className="pointer-events-none absolute -bottom-16 left-1/3 h-40 w-40 rounded-full bg-rose-200/30 blur-3xl" />

          <div className="relative flex items-center justify-between gap-5">

            <div className="max-w-2xl">

              <span className="inline-flex items-center gap-2 rounded-full border border-orange-200/80 bg-white/70 px-3 py-1 text-[10px] font-semibold tracking-wider text-[#A45A40]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#D97757]" />
                SMARTCAMPUS AI · ESPACE CANDIDAT
              </span>

              <h1 className="mt-3 text-xl font-semibold tracking-tight text-[#713F35] sm:text-2xl">
                Mes conversations
              </h1>

              <p className="mt-2 max-w-xl text-sm leading-6 text-[#80645C]">
                Retrouvez vos échanges enregistrés et reprenez
                facilement vos discussions avec votre assistant
                d’orientation.
              </p>

            </div>

            <div className="hidden h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/90 bg-white/80 text-[#B9684F] shadow-sm sm:flex">
              <WorkspaceIcon
                name="conversations"
                className="h-7 w-7"
              />
            </div>

          </div>
        </section>

        {/* Cartes statistiques */}
        <div className="grid gap-4 sm:grid-cols-2">

          {/* Nombre de conversations */}
          <section className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-md">

            <div className="flex items-center justify-between">

              <div>
                <p className="text-xs font-medium text-slate-500">
                  Conversations enregistrées
                </p>

                <p className="mt-2 text-3xl font-bold tracking-tight text-[#713F35]">
                  {currentResult && !currentResult.error
                    ? conversations.length
                    : "—"}
                </p>
              </div>

              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-orange-50 text-[#B9684F]">
                <WorkspaceIcon
                  name="conversations"
                  className="h-6 w-6"
                />
              </div>

            </div>

            <p className="mt-3 text-xs text-slate-400">
              Historique associé à votre compte
            </p>

          </section>

          {/* Confidentialité */}
          <section className="rounded-2xl border border-rose-100 bg-white p-5 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-md">

            <div className="flex items-center justify-between">

              <div>
                <p className="text-xs font-medium text-slate-500">
                  Confidentialité
                </p>

                <p className="mt-2 text-xl font-bold text-[#713F35]">
                  Espace privé
                </p>
              </div>

              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-rose-50 text-rose-700">
                <WorkspaceIcon
                  name="profile"
                  className="h-6 w-6"
                />
              </div>

            </div>

            <p className="mt-3 text-xs text-slate-400">
              Accès limité aux conversations de votre compte
            </p>

          </section>

        </div>

        {/* Historique des conversations */}
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">

          {/* En-tête */}
          <div className="flex flex-col justify-between gap-3 border-b border-slate-100 px-5 py-5 sm:flex-row sm:items-center sm:px-7">

            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Historique des échanges
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Consultez les conversations enregistrées sur votre compte.
              </p>
            </div>

            {currentResult && !currentResult.error && (
              <span className="inline-flex w-fit items-center gap-2 rounded-full border border-orange-100 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-[#A45A40]">
                {conversations.length} conversation(s)
              </span>
            )}

          </div>

          <div className="p-4 sm:p-6">

            {/* Chargement */}
            {!currentResult && (
              <div role="status" className="space-y-4">

                {[1, 2, 3].map((item) => (
                  <div
                    key={item}
                    className="flex animate-pulse items-center gap-4 rounded-2xl border border-slate-100 p-5"
                  >
                    <div className="h-12 w-12 rounded-xl bg-orange-50" />

                    <div className="flex-1 space-y-2">
                      <div className="h-4 w-48 rounded bg-slate-200" />
                      <div className="h-3 w-32 rounded bg-slate-100" />
                    </div>
                  </div>
                ))}

                <p className="text-center text-sm text-slate-400">
                  Chargement de vos conversations…
                </p>

              </div>
            )}

            {/* Erreur */}
            {currentResult?.error && (
              <div
                role="alert"
                className="rounded-2xl border border-rose-200 bg-rose-50 p-5"
              >
                <div className="flex items-start gap-3">

                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white font-bold text-rose-600">
                    !
                  </span>

                  <div>
                    <h3 className="font-semibold text-rose-800">
                      Impossible de charger l’historique
                    </h3>

                    <p className="mt-2 text-sm leading-6 text-rose-700">
                      {currentResult.error}
                    </p>
                  </div>

                </div>
              </div>
            )}

            {/* Aucune conversation */}
            {currentResult &&
              !currentResult.error &&
              !hasConversations && (
                <div className="rounded-2xl border border-dashed border-orange-200 bg-gradient-to-br from-orange-50/70 to-rose-50/70 px-5 py-12 text-center sm:py-16">

                  <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-white text-[#B9684F] shadow-sm">
                    <WorkspaceIcon
                      name="conversations"
                      className="h-8 w-8"
                    />
                  </div>

                  <h3 className="mt-5 text-lg font-semibold text-slate-900">
                    Aucune conversation pour le moment
                  </h3>

                  <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-500">
                    Vos échanges avec l’assistant apparaîtront ici.
                    Commencez une discussion pour retrouver votre
                    historique dans cet espace.
                  </p>

                  <Link
                    href="/candidate/chat"
                    className="mt-6 inline-flex items-center gap-2 rounded-xl bg-[#A45A40] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-[#874833] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#A45A40]"
                  >
                    Accéder à l’assistant
                    <span aria-hidden="true">→</span>
                  </Link>

                </div>
              )}

            {/* Liste des conversations */}
            {currentResult &&
              !currentResult.error &&
              hasConversations && (
                <ul className="space-y-3">

                  {conversations.map((conversation) => (
                    <li key={conversation.id}>

                      <Link
                        href={`/candidate/conversations/${encodeURIComponent(
                          conversation.id
                        )}`}
                        className="group flex min-w-0 items-center gap-4 rounded-2xl border border-slate-100 bg-white p-4 transition duration-300 hover:-translate-y-0.5 hover:border-orange-200 hover:bg-orange-50/40 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#A45A40] sm:p-5"
                      >

                        {/* Icône */}
                        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-orange-100 bg-orange-50 text-[#B9684F] transition group-hover:border-orange-200 group-hover:bg-orange-100">
                          <WorkspaceIcon
                            name="conversations"
                            className="h-5 w-5"
                          />
                        </span>

                        {/* Informations */}
                        <span className="min-w-0 flex-1">

                          <span className="block truncate text-sm font-semibold text-slate-900 transition group-hover:text-[#A45A40] sm:text-base">
                            {conversation.title ||
                              "Conversation sans titre"}
                          </span>

                          <time
                            dateTime={conversation.updated_at}
                            className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500"
                          >
                            <span className="h-1.5 w-1.5 rounded-full bg-[#D97757]" />
                            Mise à jour le{" "}
                            {formatDate(conversation.updated_at)}
                          </time>

                        </span>

                        {/* Flèche */}
                        <span
                          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-slate-400 transition group-hover:translate-x-1 group-hover:bg-orange-100 group-hover:text-[#A45A40]"
                          aria-hidden="true"
                        >
                          →
                        </span>

                      </Link>

                    </li>
                  ))}

                </ul>
              )}

          </div>
        </section>

        {/* Information confidentialité */}
        <section className="flex items-start gap-3 rounded-2xl border border-orange-100 bg-gradient-to-r from-orange-50/80 to-rose-50/70 p-5">

          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-[#A45A40] shadow-sm">
            <WorkspaceIcon
              name="profile"
              className="h-5 w-5"
            />
          </div>

          <div>
            <h3 className="text-sm font-semibold text-[#713F35]">
              Votre historique personnel
            </h3>

            <p className="mt-1 text-xs leading-6 text-[#80645C]">
              Les conversations affichées sont récupérées depuis
              le serveur et limitées aux conversations associées
              à votre compte.
            </p>
          </div>

        </section>

        <footer className="border-t border-slate-200 pt-5 text-center text-xs text-slate-400">
          SmartCampus AI · Espace candidat
        </footer>

      </div>
    </CandidatePage>
  );
}
