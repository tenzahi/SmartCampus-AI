
"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import CompanionPreinscriptionPanel from "@/components/CompanionPreinscriptionPanel";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { useAuth } from "@/lib/AuthContext";
import {
  ApiError,
  CHAT_MESSAGE_MAX_LENGTH,
  getMyConversation,
  sendMessage,
} from "@/lib/api";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

type ChatState =
  | "checking"
  | "ready"
  | "missing"
  | "not-claimed"
  | "unavailable";

export default function CandidateChatPage() {
  const { token, user } = useAuth();

  const [chatState, setChatState] = useState<ChatState>("checking");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [messagesOwner, setMessagesOwner] = useState<number | null>(null);
  const [conversationId, setConversationId] = useState("");
  const [conversationOwner, setConversationOwner] = useState<number | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"orientation" | "companion">("orientation");

  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;

    Promise.resolve().then(() => {
      if (!active) return;

      try {
        const claimedKey =
          user?.id === undefined
            ? null
            : `candidate_claimed_session_${user.id}`;

        const claimed = JSON.parse(
          (claimedKey && localStorage.getItem(claimedKey)) || "null"
        ) as
          | {
              sessionId?: string;
              guestToken?: string;
              candidateId?: number;
            }
          | null;

        setChatState(
          claimed?.sessionId &&
            claimed.guestToken &&
            claimed.candidateId === user?.id
            ? "ready"
            : localStorage.getItem("guest_session_id") &&
                localStorage.getItem("guest_token")
              ? "not-claimed"
              : "missing"
        );
      } catch {
        if (user?.id !== undefined) {
          localStorage.removeItem(
            `candidate_claimed_session_${user.id}`
          );
        }

        setChatState(
          localStorage.getItem("guest_session_id") &&
            localStorage.getItem("guest_token")
            ? "not-claimed"
            : "missing"
        );
      }
    });

    return () => {
      active = false;
    };
  }, [user?.id]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [messages, sending]);

  const handleSend = async (
    event: FormEvent<HTMLFormElement>
  ) => {
    event.preventDefault();

    const message = input.trim();

    let claimed:
      | {
          sessionId?: string;
          guestToken?: string;
          candidateId?: number;
        }
      | null;

    try {
      const claimedKey =
        user?.id === undefined
          ? null
          : `candidate_claimed_session_${user.id}`;

      claimed = JSON.parse(
        (claimedKey && localStorage.getItem(claimedKey)) || "null"
      );
    } catch {
      if (user?.id !== undefined) {
        localStorage.removeItem(
          `candidate_claimed_session_${user.id}`
        );
      }

      setChatState("not-claimed");
      return;
    }

    const sessionId = claimed?.sessionId;
    const guestToken = claimed?.guestToken;

    if (
      !message ||
      !sessionId ||
      !guestToken ||
      !token ||
      user?.id === undefined ||
      claimed?.candidateId !== user.id ||
      sending ||
      chatState !== "ready"
    ) {
      return;
    }

    setInput("");
    setError("");
    setSending(true);

    setMessages((previous) =>
      messagesOwner === user.id
        ? [...previous, { role: "user", content: message }]
        : [{ role: "user", content: message }]
    );

    setMessagesOwner(user.id);

    try {
      const response = await sendMessage(
        sessionId,
        guestToken,
        message,
        token
      );

      setConversationId(response.conversation_id);
      setConversationOwner(user.id);

      setMessages((previous) => [
        ...previous,
        { role: "assistant", content: response.answer },
      ]);

      try {
        const detail = await getMyConversation(
          response.conversation_id,
          token
        );

        setMessages(
          detail.messages
            .filter(
              ({ role }) =>
                role === "user" || role === "assistant"
            )
            .map(({ role, content }) => ({
              role: role === "user" ? "user" : "assistant",
              content,
            }))
        );
      } catch {
        // Le message reste visible si la récupération échoue.
      }
    } catch (sendError) {
      setError(
        sendError instanceof Error
          ? sendError.message
          : "Impossible d’envoyer le message."
      );

      setMessages((previous) => previous.slice(0, -1));

      if (
        sendError instanceof ApiError &&
        (sendError.status === 401 || sendError.status === 403)
      ) {
        setChatState("unavailable");
      }
    } finally {
      setSending(false);
    }
  };

  const visibleMessages =
    user?.id === messagesOwner ? messages : [];

  return (
    <CandidatePage
      title="Assistant d’orientation"
      description="Votre espace intelligent pour vous accompagner dans votre parcours académique."
    >
      <div className="mx-auto w-full max-w-6xl space-y-5 pb-6">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Mode d'assistant">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "orientation"}
            onClick={() => setMode("orientation")}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
              mode === "orientation"
                ? "bg-blue-600 text-white"
                : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            Assistant d&apos;orientation
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "companion"}
            onClick={() => setMode("companion")}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
              mode === "companion"
                ? "bg-blue-600 text-white"
                : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            Accompagnement préinscription (SA-76)
          </button>
        </div>

        {mode === "companion" ? (
          <CompanionPreinscriptionPanel token={token} />
        ) : (
          <>

        {/* Bannière pastel - Assistant */}
        <section className="relative overflow-hidden rounded-2xl border border-sky-100 bg-gradient-to-r from-[#EAF7FF] via-[#EEF2FF] to-[#F3F0FF] px-6 py-6 shadow-sm sm:px-8 sm:py-7">
          <div className="pointer-events-none absolute -right-12 -top-16 h-48 w-48 rounded-full bg-indigo-200/30 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-16 left-1/3 h-40 w-40 rounded-full bg-cyan-200/30 blur-3xl" />

          <div className="relative flex items-center justify-between gap-5">
            <div className="max-w-2xl">
              <span className="inline-flex items-center gap-2 rounded-full border border-sky-200/80 bg-white/70 px-3 py-1 text-[10px] font-semibold tracking-wider text-sky-800">
                <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                SMARTCAMPUS AI · ASSISTANT
              </span>

              <h1 className="mt-3 text-xl font-semibold tracking-tight text-[#243B70] sm:text-2xl">
                Assistant d’orientation
              </h1>

              <p className="mt-2 max-w-xl text-sm leading-6 text-slate-600">
                Posez vos questions et obtenez un accompagnement
                intelligent pour votre parcours académique.
              </p>
            </div>

            <div className="hidden h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/90 bg-white/80 text-sky-700 shadow-sm sm:flex">
              <WorkspaceIcon name="assistant" className="h-7 w-7" />
            </div>
          </div>
        </section>

        {/* Vérification de session */}
        {chatState === "checking" && (
          <section
            className="rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-sm"
            role="status"
          >
            <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-sky-100 border-t-sky-600" />
            <p className="mt-4 text-sm font-medium text-slate-600">
              Vérification de votre session...
            </p>
          </section>
        )}

        {/* Session manquante */}
        {chatState === "missing" && (
          <section className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm sm:p-9">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-sky-50 text-sky-700">
              <WorkspaceIcon name="assistant" className="h-7 w-7" />
            </div>

            <h2 className="mt-5 text-xl font-bold text-slate-900">
              Aucune session de chat rattachée
            </h2>

            <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-600">
              Pour commencer une discussion, utilisez d’abord le chat
              visiteur. Vous pourrez ensuite demander explicitement
              son rattachement depuis votre tableau de bord.
            </p>

            <Link
              href="/"
              className="candidate-primary-button mt-6 inline-flex rounded-xl px-5 py-3 text-sm font-semibold"
            >
              Ouvrir le chat visiteur
            </Link>
          </section>
        )}

        {/* Session non rattachée */}
        {chatState === "not-claimed" && (
          <section className="rounded-3xl border border-indigo-100 bg-gradient-to-br from-white to-indigo-50/70 p-7 shadow-sm sm:p-9">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
              <WorkspaceIcon name="lock" className="h-7 w-7" />
            </div>

            <h2 className="mt-5 text-xl font-bold text-blue-950">
              Consentement requis
            </h2>

            <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-600">
              Cette session n’est pas identifiée comme rattachée à
              votre compte. Aucun message ne sera envoyé. Vérifiez
              la session depuis le tableau de bord et confirmez
              le rattachement si vous le souhaitez.
            </p>

            <Link
              href="/candidate/dashboard"
              className="candidate-primary-button mt-6 inline-flex rounded-xl px-5 py-3 text-sm font-semibold"
            >
              Vérifier le rattachement
            </Link>
          </section>
        )}

        {/* Session indisponible */}
        {chatState === "unavailable" && (
          <section
            className="rounded-3xl border border-rose-200 bg-rose-50 p-6"
            role="alert"
          >
            <h2 className="font-semibold text-rose-900">
              Session indisponible
            </h2>

            <p className="mt-2 text-sm leading-6 text-rose-700">
              {error || "La session n’est pas disponible."}
              {" "}Consultez votre historique ou retournez au tableau de bord.
            </p>

            <Link
              href="/candidate/conversations"
              className="mt-4 inline-flex text-sm font-semibold text-rose-800 underline"
            >
              Consulter mon historique
            </Link>
          </section>
        )}

        {/* Interface principale du chat */}
        {chatState === "ready" && (
          <section className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-lg shadow-slate-200/50">

            {/* Barre supérieure */}
            <div className="flex items-center justify-between gap-3 border-b border-slate-100 bg-white px-4 py-4 sm:px-6">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-500 to-indigo-600 text-white shadow-md shadow-sky-200">
                  <WorkspaceIcon
                    name="assistant"
                    className="h-6 w-6"
                  />
                </div>

                <div className="min-w-0">
                  <h2 className="truncate text-sm font-bold text-slate-900 sm:text-base">
                    SmartCampus Assistant
                  </h2>

                  <div className="mt-1 flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    <p className="text-xs text-slate-500">
                      Votre assistant d’orientation
                    </p>
                  </div>
                </div>
              </div>

              <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-100 bg-emerald-50 px-3 py-1.5 text-[10px] font-semibold text-emerald-700 sm:text-xs">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Session active
              </span>
            </div>

            {/* Zone des messages */}
            <div
              className="h-[430px] space-y-6 overflow-y-auto bg-gradient-to-b from-sky-50/40 via-slate-50/50 to-white p-4 sm:h-[500px] sm:p-7"
              aria-live="polite"
              aria-label="Messages de la conversation"
            >
              {/* Écran d'accueil */}
              {visibleMessages.length === 0 && (
                <div className="flex min-h-full flex-col items-center justify-center py-8 text-center">
                  <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-gradient-to-br from-sky-100 to-indigo-100 text-sky-700 shadow-sm">
                    <WorkspaceIcon
                      name="assistant"
                      className="h-10 w-10"
                    />
                  </div>

                  <h3 className="mt-6 text-xl font-bold text-slate-900">
                    Bonjour ! Comment puis-je vous aider ?
                  </h3>

                  <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">
                    Je suis votre assistant SmartCampus AI.
                    Posez-moi vos questions sur les formations,
                    les admissions et votre orientation académique.
                  </p>

                  <div className="mt-6 flex flex-wrap justify-center gap-2">
                    {[
                      "Les formations disponibles",
                      "Les conditions d’admission",
                      "Mon orientation académique",
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => {
                          setInput(suggestion);
                          inputRef.current?.focus();
                        }}
                        className="rounded-full border border-sky-100 bg-white px-3 py-2 text-xs font-medium text-sky-800 transition hover:border-sky-300 hover:bg-sky-50"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Messages */}
              {visibleMessages.map((message, index) => (
                <div
                  key={`${index}-${message.role}`}
                  className={`flex items-end gap-3 ${
                    message.role === "user"
                      ? "justify-end"
                      : "justify-start"
                  }`}
                >
                  {message.role === "assistant" && (
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-xs font-bold text-white shadow-sm">
                      IA
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] sm:max-w-[75%] ${
                      message.role === "user" ? "order-1" : ""
                    }`}
                  >
                    <p
                      className={`mb-1.5 text-[11px] font-semibold ${
                        message.role === "user"
                          ? "text-right text-sky-700"
                          : "text-left text-indigo-700"
                      }`}
                    >
                      {message.role === "user"
                        ? "Vous"
                        : "SmartCampus AI"}
                    </p>

                    <div
                      className={`whitespace-pre-wrap break-words rounded-2xl px-4 py-3.5 text-sm leading-7 ${
                        message.role === "user"
                          ? "rounded-br-md bg-gradient-to-br from-sky-600 to-indigo-600 text-white shadow-md shadow-sky-200/60"
                          : "rounded-bl-md border border-slate-200 bg-white text-slate-700 shadow-sm"
                      }`}
                    >
                      {message.content}
                    </div>
                  </div>

                  {message.role === "user" && (
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-xs font-bold text-sky-800">
                      VO
                    </div>
                  )}
                </div>
              ))}

              {/* Indicateur de réponse */}
              {sending && (
                <div
                  className="flex items-end gap-3"
                  role="status"
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-xs font-bold text-white">
                    IA
                  </div>

                  <div className="rounded-2xl rounded-bl-md border border-sky-100 bg-white px-4 py-3 shadow-sm">
                    <p className="mb-2 text-xs font-medium text-slate-500">
                      SmartCampus AI prépare une réponse
                    </p>

                    <div className="flex gap-1.5">
                      <span className="h-2 w-2 animate-bounce rounded-full bg-sky-500" />
                      <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-500 [animation-delay:150ms]" />
                      <span className="h-2 w-2 animate-bounce rounded-full bg-violet-500 [animation-delay:300ms]" />
                    </div>
                  </div>
                </div>
              )}

              <div ref={bottomRef} />
            </div>

            {/* Erreur d'envoi */}
            {error && (
              <div
                role="alert"
                className="border-t border-rose-100 bg-rose-50 px-5 py-3 text-sm text-rose-700"
              >
                {error}
              </div>
            )}

            {/* Zone de saisie */}
            <div className="border-t border-slate-100 bg-white p-4 sm:p-5">
              <form
                onSubmit={handleSend}
                className="flex items-end gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-2 transition focus-within:border-sky-300 focus-within:bg-white focus-within:ring-4 focus-within:ring-sky-50"
              >
                <label
                  htmlFor="candidate-chat-message"
                  className="sr-only"
                >
                  Votre message
                </label>

                <input
                  ref={inputRef}
                  id="candidate-chat-message"
                  value={input}
                  maxLength={CHAT_MESSAGE_MAX_LENGTH}
                  onChange={(event) => setInput(event.target.value)}
                  disabled={sending}
                  placeholder="Écrivez votre question ici..."
                  className="min-w-0 flex-1 bg-transparent px-3 py-3 text-sm text-slate-900 outline-none placeholder:text-slate-400 disabled:opacity-50"
                />

                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  aria-label="Envoyer le message"
                  className="flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sky-600 to-indigo-600 px-4 text-sm font-semibold text-white shadow-md shadow-sky-200 transition hover:-translate-y-0.5 hover:shadow-lg disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:translate-y-0"
                >
                  <span className="hidden sm:inline">Envoyer</span>
                  <span aria-hidden="true">➤</span>
                </button>
              </form>

              <div className="mt-2 flex items-center justify-between gap-3 px-2">
                <p className="text-[11px] text-slate-400">
                  SmartCampus AI · Assistant d’orientation
                </p>

                <p className="text-[11px] tabular-nums text-slate-400">
                  {input.length}/{CHAT_MESSAGE_MAX_LENGTH}
                </p>
              </div>
            </div>

            {/* Lien vers l'historique */}
            {conversationId && user?.id === conversationOwner && (
              <div className="border-t border-slate-100 bg-slate-50/70 px-5 py-3">
                <Link
                  href={`/candidate/conversations/${encodeURIComponent(
                    conversationId
                  )}`}
                  className="inline-flex items-center gap-2 text-xs font-semibold text-sky-700 transition hover:text-indigo-700"
                >
                  Consulter cette conversation dans l’historique
                  <span aria-hidden="true">→</span>
                </Link>
              </div>
            )}
          </section>
        )}
          </>
        )}

        <p className="text-center text-xs text-slate-400">
          SmartCampus AI · Votre accompagnement académique intelligent
        </p>
      </div>
    </CandidatePage>
  );
}
