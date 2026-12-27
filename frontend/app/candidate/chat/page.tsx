
"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import CompanionPreinscriptionPanel from "@/components/CompanionPreinscriptionPanel";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import AssistantExtras from "@/components/chat/AssistantExtras";
import type { UiMessage } from "@/components/chat/chatTypes";
import { useAuth } from "@/lib/AuthContext";
import {
  ApiError,
  CHAT_MESSAGE_MAX_LENGTH,
  claimSession,
  createGuestSession,
  getMyConversation,
  MessageFeedback,
  sendMessage,
  upsertMessageFeedback,
} from "@/lib/api";
import { claimGuestSessionForCandidate } from "@/lib/guestSession";

type FeedbackReasonCode = "incorrect" | "incomplete" | "irrelevant";

type ChatMessage = UiMessage & {
  id?: number;
  role: "user" | "assistant";
  feedback?: MessageFeedback | null;
};

const FEEDBACK_REASON_OPTIONS: { value: FeedbackReasonCode; label: string }[] = [
  { value: "incorrect", label: "Réponse incorrecte" },
  { value: "incomplete", label: "Réponse incomplète" },
  { value: "irrelevant", label: "Réponse non pertinente" },
];

type ReplyExtras = {
  sources?: UiMessage["sources"];
  clarification_questions?: string[];
  degraded?: boolean;
};

function extrasFromReply(reply: ReplyExtras): Pick<ChatMessage, "sources" | "clarificationQuestions" | "degraded"> {
  return {
    sources: reply.sources ?? [],
    clarificationQuestions: reply.clarification_questions ?? [],
    degraded: reply.degraded ?? false,
  };
}

/** Messages persistés : les sources, précisions et avis des réponses sont rechargés avec l'historique. */
function fromHistory(
  messages: {
    id?: number;
    role: string;
    content: string;
    feedback?: MessageFeedback | null;
    sources?: UiMessage["sources"];
    clarification_questions?: string[];
    degraded?: boolean;
  }[],
): ChatMessage[] {
  return messages
    .filter(({ role }) => role === "user" || role === "assistant")
    .map((message) =>
      message.role === "user"
        ? { id: message.id, role: "user" as const, content: message.content }
        : {
            id: message.id,
            role: "assistant" as const,
            content: message.content,
            feedback: message.feedback ?? null,
            ...extrasFromReply(message),
          },
    );
}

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
  const [failedSend, setFailedSend] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const [mode, setMode] = useState<"orientation" | "companion">("orientation");
  const [pendingStart, setPendingStart] = useState(false);
  const [attaching, setAttaching] = useState(false);
  const [feedbackDrafts, setFeedbackDrafts] = useState<Record<number, { reason_code: FeedbackReasonCode | ""; comment: string }>>({});
  const [feedbackSavingId, setFeedbackSavingId] = useState<number | null>(null);
  const [feedbackErrors, setFeedbackErrors] = useState<Record<number, string>>({});
  const [feedbackOpenId, setFeedbackOpenId] = useState<number | null>(null);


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

    // Nouvelle conversation démarrée depuis cette page : on crée la session,
    // on envoie le 1er message, puis on la rattache au compte du candidat.
    if (pendingStart && chatState !== "ready") {
      if (!message || !token || user?.id === undefined || sending) return;

      setInput("");
      setError("");
      setSending(true);
      setMessages([{ role: "user", content: message }]);
      setMessagesOwner(user.id);

      try {
        const session = await createGuestSession();
        const first = await sendMessage(session.guest_session_id, session.guest_token, message);
        await claimSession(session.guest_session_id, session.guest_token, token);
        localStorage.setItem(
          `candidate_claimed_session_${user.id}`,
          JSON.stringify({
            sessionId: session.guest_session_id,
            guestToken: session.guest_token,
            candidateId: user.id,
          })
        );
        setConversationId(first.conversation_id);
        setConversationOwner(user.id);
        setMessages([
          { role: "user", content: message },
          { role: "assistant", content: first.answer, id: first.assistant_message_id, feedback: null, ...extrasFromReply(first) },
        ]);
        setPendingStart(false);
        setChatState("ready");
      } catch (startError) {
        setMessages([]);
        setError(
          startError instanceof Error
            ? startError.message
            : "Impossible de démarrer la conversation."
        );
      } finally {
        setSending(false);
      }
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
    setFailedSend(false);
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
        {
          role: "assistant",
          content: response.answer,
          id: response.assistant_message_id,
          feedback: null,
          ...extrasFromReply(response),
        },
      ]);

      try {
        const detail = await getMyConversation(
          response.conversation_id,
          token
        );

        setMessages(fromHistory(detail.messages));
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
      // Le message n'est pas perdu : il revient dans la zone de saisie pour être renvoyé.
      setInput(message);
      setFailedSend(true);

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

  const attachVisitorSession = async () => {
    const sessionId = localStorage.getItem("guest_session_id");
    const guestToken = localStorage.getItem("guest_token");
    if (!token || user?.id === undefined || !sessionId || !guestToken) {
      setPendingStart(true);
      return;
    }
    setAttaching(true);
    setError("");
    try {
      const result = await claimGuestSessionForCandidate(sessionId, guestToken, token, user.id);
      if (result.status === "empty") {
        // Session visiteur sans message : on démarre simplement une nouvelle conversation.
        setPendingStart(true);
        return;
      }
      const firstConversation = result.conversation_ids[0];
      if (firstConversation) {
        try {
          const detail = await getMyConversation(firstConversation, token);
          setConversationId(firstConversation);
          setConversationOwner(user.id);
          setMessages(fromHistory(detail.messages));
          setMessagesOwner(user.id);
        } catch {
          // L'historique reste disponible dans « Conversations ».
        }
      }
      setChatState("ready");
    } catch (attachError) {
      setError(
        attachError instanceof Error
          ? attachError.message
          : "Impossible de rattacher cette conversation."
      );
    } finally {
      setAttaching(false);
    }
  };

  const canChat = chatState === "ready" || pendingStart;

  const visibleMessages =
    user?.id === messagesOwner ? messages : [];

  const updateMessageFeedback = (messageId: number, feedback: MessageFeedback | null) => {
    setMessages((previous) =>
      previous.map((message) =>
        message.id === messageId ? { ...message, feedback } : message
      )
    );
  };

  const getFeedbackDraft = (messageId: number, feedback?: MessageFeedback | null) => {
    const draft = feedbackDrafts[messageId];
    if (draft) return draft;
    return {
      reason_code: feedback?.reason_code ?? "",
      comment: feedback?.comment ?? "",
    };
  };

  const setFeedbackDraft = (
    messageId: number,
    patch: Partial<{ reason_code: FeedbackReasonCode | ""; comment: string }>,
    currentFeedback?: MessageFeedback | null
  ) => {
    setFeedbackDrafts((previous) => {
      const current = previous[messageId] ?? {
        reason_code: currentFeedback?.reason_code ?? "",
        comment: currentFeedback?.comment ?? "",
      };
      return { ...previous, [messageId]: { ...current, ...patch } };
    });
  };

  const submitFeedback = async (
    messageId: number,
    rating: "useful" | "not_useful",
    currentFeedback?: MessageFeedback | null
  ) => {
    if (!token) return;
    const draft = getFeedbackDraft(messageId, currentFeedback);
    if (rating === "not_useful" && !draft.reason_code) {
      setFeedbackErrors((previous) => ({
        ...previous,
        [messageId]: "Veuillez sélectionner un motif.",
      }));
      setFeedbackOpenId(messageId);
      return;
    }

    setFeedbackSavingId(messageId);
    setFeedbackErrors((previous) => ({ ...previous, [messageId]: "" }));
    try {
      const saved = await upsertMessageFeedback(
        messageId,
        rating === "useful"
          ? { rating }
          : {
              rating,
              reason_code: draft.reason_code as FeedbackReasonCode,
              comment: draft.comment || null,
            },
        token
      );
      updateMessageFeedback(messageId, {
        rating: saved.rating,
        reason_code: saved.reason_code,
        comment: saved.comment,
      });
      if (rating === "useful") {
        setFeedbackOpenId(null);
        setFeedbackDrafts((previous) => ({
          ...previous,
          [messageId]: { reason_code: "", comment: "" },
        }));
      } else {
        setFeedbackOpenId(null);
        setFeedbackDrafts((previous) => ({
          ...previous,
          [messageId]: {
            reason_code: saved.reason_code ?? "",
            comment: saved.comment ?? "",
          },
        }));
      }
    } catch (submitError) {
      setFeedbackErrors((previous) => ({
        ...previous,
        [messageId]:
          submitError instanceof Error
            ? submitError.message
            : "Impossible d'enregistrer votre avis.",
      }));
    } finally {
      setFeedbackSavingId(null);
    }
  };

  return (
    <CandidatePage
      title="Assistant d’orientation"
      description="Votre espace intelligent pour vous accompagner dans votre parcours académique."
      showHeader={false}
    >
      <div className="mx-auto w-full max-w-6xl space-y-5 pb-6">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Mode d'assistant">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "orientation"}
            onClick={() => setMode("orientation")}
            className={`rounded-full px-4 py-2 text-sm font-medium transition ${
              mode === "orientation"
                ? "sc-btn-primary"
                : "border border-[#e7e3fb] bg-white text-slate-700 hover:bg-indigo-50"
            }`}
          >
            Assistant d&apos;orientation
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "companion"}
            onClick={() => setMode("companion")}
            className={`rounded-full px-4 py-2 text-sm font-medium transition ${
              mode === "companion"
                ? "sc-btn-primary"
                : "border border-[#e7e3fb] bg-white text-slate-700 hover:bg-indigo-50"
            }`}
          >
            Accompagnement préinscription (SA-76)
          </button>
        </div>

        {mode === "companion" ? (
          <CompanionPreinscriptionPanel token={token} />
        ) : (
          <>

        {/* Bandeau de l'assistant */}
        <section className="sc-hero px-6 py-6 sm:px-8">
          <div className="relative flex items-center justify-between gap-5">
            <div className="max-w-2xl">
              <span className="sc-glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-[10px] font-semibold tracking-wider text-white">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
                SMARTCAMPUS AI · ASSISTANT
              </span>
              <h1 className="mt-3 text-xl font-bold tracking-tight sm:text-2xl">
                Assistant d’orientation
              </h1>
              <p className="mt-2 max-w-xl text-sm leading-6 text-violet-100/90">
                Posez vos questions et obtenez des réponses basées sur les documents officiels de l’IIT et de l’ISB.
              </p>
            </div>
            <div className="sc-glass hidden h-14 w-14 shrink-0 items-center justify-center rounded-2xl text-white sm:flex">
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

        {/* Pas encore de conversation : on démarre ici, sans détour */}
        {chatState === "missing" && !pendingStart && (
          <section className="sc-card p-7 sm:p-9">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
              <WorkspaceIcon name="assistant" className="h-7 w-7" />
            </div>
            <h2 className="mt-5 text-xl font-bold text-[#1c1838]">
              Démarrez une conversation avec l’assistant
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-600">
              Posez vos questions sur les formations, les frais et les admissions.
              La conversation sera enregistrée dans votre compte pour que vous
              puissiez la retrouver plus tard.
            </p>
            <button
              type="button"
              onClick={() => setPendingStart(true)}
              className="sc-btn-primary mt-6 rounded-full px-6 py-3 text-sm font-semibold"
            >
              Démarrer une conversation
              <span aria-hidden="true">→</span>
            </button>
          </section>
        )}

        {/* Une conversation visiteur existe dans ce navigateur */}
        {chatState === "not-claimed" && !pendingStart && (
          <section className="sc-card bg-gradient-to-br from-white to-indigo-50/70 p-7 sm:p-9">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
              <WorkspaceIcon name="lock" className="h-7 w-7" />
            </div>
            <h2 className="mt-5 text-xl font-bold text-[#1c1838]">
              Reprendre votre conversation visiteur ?
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-600">
              Une conversation commencée avant votre connexion existe dans ce navigateur.
              Avec votre accord, elle sera ajoutée à votre compte. Vous pouvez aussi
              commencer une nouvelle conversation.
            </p>
            {error && (
              <p role="alert" className="mt-3 text-sm text-rose-700">
                {error}
              </p>
            )}
            <div className="mt-6 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => void attachVisitorSession()}
                disabled={attaching}
                className="sc-btn-primary rounded-full px-6 py-3 text-sm font-semibold"
              >
                {attaching ? "Rattachement…" : "Rattacher et continuer"}
              </button>
              <button
                type="button"
                onClick={() => setPendingStart(true)}
                disabled={attaching}
                className="sc-btn-secondary rounded-full px-6 py-3 text-sm font-semibold"
              >
                Nouvelle conversation
              </button>
            </div>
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
        {canChat && (
          <section className="sc-card overflow-hidden">

            {/* Barre supérieure */}
            <div className="flex items-center justify-between gap-3 border-b border-slate-100 bg-white px-4 py-4 sm:px-6">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-md shadow-indigo-200">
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
                {chatState === "ready" ? "Session active" : "Nouvelle conversation"}
              </span>
            </div>

            {/* Zone des messages */}
            <div
              className="h-[430px] space-y-6 overflow-y-auto bg-gradient-to-b from-indigo-50/40 via-white to-white p-4 sm:h-[500px] sm:p-7"
              aria-live="polite"
              aria-label="Messages de la conversation"
            >
              {/* Écran d'accueil */}
              {visibleMessages.length === 0 && (
                <div className="flex min-h-full flex-col items-center justify-center py-8 text-center">
                  <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-gradient-to-br from-indigo-100 to-violet-100 text-indigo-600 shadow-sm">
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
                        className="rounded-full border border-indigo-100 bg-white px-3 py-2 text-xs font-medium text-indigo-700 transition hover:border-indigo-300 hover:bg-indigo-50"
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
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-xs font-bold text-white shadow-sm">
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
                          ? "text-right text-indigo-600"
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
                          ? "rounded-br-md bg-gradient-to-br from-indigo-600 to-violet-500 text-white shadow-md shadow-indigo-200/60"
                          : "rounded-bl-md border border-slate-200 bg-white text-slate-700 shadow-sm"
                      }`}
                    >
                      {message.content}
                    </div>
                    <AssistantExtras
                      message={message}
                      onPickClarification={(question) => {
                        setInput(`À la question « ${question} » : `);
                        inputRef.current?.focus();
                      }}
                      onRetry={() => {
                        const lastUser = [...visibleMessages].reverse().find((m) => m.role === "user");
                        if (lastUser) {
                          setInput(lastUser.content);
                          setTimeout(() => formRef.current?.requestSubmit(), 0);
                        }
                      }}
                      retryDisabled={sending}
                    />

                    {message.role === "assistant" && typeof message.id === "number" && (
                      <div className="mt-2 rounded-2xl border border-slate-100 bg-slate-50/80 px-3 py-2.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[11px] font-medium text-slate-500">
                            Cette réponse vous a-t-elle aidé ?
                          </span>
                          <button
                            type="button"
                            aria-pressed={message.feedback?.rating === "useful"}
                            disabled={feedbackSavingId === message.id}
                            onClick={() => void submitFeedback(message.id as number, "useful", message.feedback)}
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                              message.feedback?.rating === "useful"
                                ? "border-indigo-200 bg-indigo-600 text-white"
                                : "border-slate-200 bg-white text-slate-600 hover:border-indigo-200 hover:text-indigo-700"
                            } disabled:cursor-not-allowed disabled:opacity-60`}
                          >
                            <span aria-hidden="true">👍</span>
                            Utile
                          </button>
                          <button
                            type="button"
                            aria-pressed={message.feedback?.rating === "not_useful"}
                            disabled={feedbackSavingId === message.id}
                            onClick={() => {
                              setFeedbackOpenId(message.id as number);
                              setFeedbackDraft(message.id as number, {}, message.feedback);
                              setFeedbackErrors((previous) => ({ ...previous, [message.id as number]: "" }));
                            }}
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                              message.feedback?.rating === "not_useful"
                                ? "border-rose-200 bg-rose-50 text-rose-700"
                                : "border-slate-200 bg-white text-slate-600 hover:border-rose-200 hover:text-rose-700"
                            } disabled:cursor-not-allowed disabled:opacity-60`}
                          >
                            <span aria-hidden="true">👎</span>
                            Pas utile
                          </button>
                          {feedbackSavingId === message.id && (
                            <span className="text-[11px] text-slate-400">Enregistrement...</span>
                          )}
                          {feedbackSavingId !== message.id && message.feedback && (
                            <span className="text-[11px] text-emerald-600">Avis enregistré</span>
                          )}
                        </div>

                        {(feedbackOpenId === message.id || message.feedback?.rating === "not_useful") && (
                          <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
                            <p className="text-[11px] font-medium text-slate-600">
                              Dites-nous ce qui n&apos;allait pas (facultatif pour le commentaire)
                            </p>
                            <label className="block">
                              <span className="mb-1 block text-[11px] text-slate-500">Motif</span>
                              <select
                                value={getFeedbackDraft(message.id, message.feedback).reason_code}
                                onChange={(event) =>
                                  setFeedbackDraft(
                                    message.id as number,
                                    { reason_code: event.target.value as FeedbackReasonCode | "" },
                                    message.feedback
                                  )
                                }
                                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 outline-none transition focus:border-indigo-300 focus:ring-4 focus:ring-indigo-50"
                              >
                                <option value="">Sélectionner un motif</option>
                                {FEEDBACK_REASON_OPTIONS.map((option) => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <label className="block">
                              <span className="mb-1 block text-[11px] text-slate-500">Commentaire (facultatif)</span>
                              <textarea
                                value={getFeedbackDraft(message.id, message.feedback).comment}
                                onChange={(event) =>
                                  setFeedbackDraft(
                                    message.id as number,
                                    { comment: event.target.value },
                                    message.feedback
                                  )
                                }
                                rows={2}
                                maxLength={1000}
                                placeholder="Précisez ce qui peut être amélioré..."
                                className="w-full resize-y rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-indigo-300 focus:ring-4 focus:ring-indigo-50"
                              />
                            </label>
                            {feedbackErrors[message.id] && (
                              <p className="text-[11px] text-rose-600" role="alert">
                                {feedbackErrors[message.id]}
                              </p>
                            )}
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                disabled={feedbackSavingId === message.id}
                                onClick={() => void submitFeedback(message.id as number, "not_useful", message.feedback)}
                                className="inline-flex items-center rounded-full bg-indigo-600 px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                              >
                                Envoyer l&apos;avis
                              </button>
                              {feedbackOpenId === message.id && message.feedback?.rating !== "not_useful" && (
                                <button
                                  type="button"
                                  onClick={() => setFeedbackOpenId(null)}
                                  className="text-[11px] font-medium text-slate-500 hover:text-slate-700"
                                >
                                  Annuler
                                </button>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {message.role === "user" && (
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-100 text-xs font-bold text-indigo-700">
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
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-xs font-bold text-white">
                    IA
                  </div>

                  <div className="rounded-2xl rounded-bl-md border border-indigo-100 bg-white px-4 py-3 shadow-sm">
                    <p className="mb-2 text-xs font-medium text-slate-500">
                      SmartCampus AI prépare une réponse
                    </p>

                    <div className="flex gap-1.5">
                      <span className="h-2 w-2 animate-bounce rounded-full bg-indigo-500" />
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
                {failedSend && input.trim() && (
                  <button
                    type="button"
                    onClick={() => formRef.current?.requestSubmit()}
                    disabled={sending}
                    className="ml-3 rounded-full bg-rose-600 px-4 py-1 text-xs font-bold text-white transition hover:bg-rose-700 disabled:opacity-50"
                  >
                    Réessayer
                  </button>
                )}
              </div>
            )}

            {/* Zone de saisie */}
            <div className="border-t border-slate-100 bg-white p-4 sm:p-5">
              <form
                ref={formRef}
                onSubmit={handleSend}
                className="flex items-end gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-2 transition focus-within:border-indigo-300 focus-within:bg-white focus-within:ring-4 focus-within:ring-indigo-50"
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
                  className="flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-500 px-4 text-sm font-semibold text-white shadow-md shadow-indigo-200 transition hover:-translate-y-0.5 hover:shadow-lg disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:translate-y-0"
                >
                  <span className="hidden sm:inline">Envoyer</span>
                  <span aria-hidden="true">➤</span>
                </button>
              </form>

              {/* Orientation depuis le chat (SA-87) */}
              <div className="mt-3 flex flex-wrap items-center gap-2 px-2" aria-label="Raccourcis">
                <button
                  type="button"
                  disabled={sending}
                  onClick={() => {
                    setInput("Je souhaite une orientation personnalisée. Voici mon diplôme, mon niveau et mes objectifs : ");
                    inputRef.current?.focus();
                  }}
                  className="rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-50"
                >
                  Demander une orientation
                </button>
                <Link href="/candidate/orientation" className="rounded-full border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50">
                  Formulaire d&apos;orientation
                </Link>
                <Link href="/candidate/formations" className="rounded-full border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50">
                  Voir les formations
                </Link>
              </div>

              <div className="mt-2 flex items-center justify-between gap-3 px-2">
                <p className="text-[11px] text-slate-400">
                  {pendingStart && chatState !== "ready"
                    ? "En envoyant votre premier message, la conversation est enregistrée dans votre compte."
                    : "SmartCampus AI · Assistant d’orientation"}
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
                  className="inline-flex items-center gap-2 text-xs font-semibold text-indigo-600 transition hover:text-indigo-800"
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
