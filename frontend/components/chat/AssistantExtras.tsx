"use client";

import ClarificationCard from "./ClarificationCard";
import MessageSources from "./MessageSources";
import type { UiMessage } from "./chatTypes";

/** Éléments affichés sous une réponse de l'assistant : sources, précisions, nouvel essai. */
export default function AssistantExtras({
  message,
  onPickClarification,
  onRetry,
  retryDisabled,
}: {
  message: UiMessage;
  onPickClarification: (question: string) => void;
  onRetry?: () => void;
  retryDisabled?: boolean;
}) {
  if (message.role !== "assistant") return null;
  return (
    <>
      {message.degraded && onRetry && (
        <button type="button" onClick={onRetry} disabled={retryDisabled}
          className="mt-3 rounded-full bg-slate-900 px-4 py-1.5 text-xs font-bold text-white transition hover:bg-slate-700 disabled:opacity-50">
          Réessayer
        </button>
      )}
      {!message.degraded && message.sources !== undefined && <MessageSources sources={message.sources} />}
      {message.clarificationQuestions && message.clarificationQuestions.length > 0 && (
        <ClarificationCard questions={message.clarificationQuestions} onPick={onPickClarification} />
      )}
    </>
  );
}
