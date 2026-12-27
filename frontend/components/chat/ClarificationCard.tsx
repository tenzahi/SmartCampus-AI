"use client";

/** Demandes de précision de l'assistant, extraites de sa réponse réelle. */
export default function ClarificationCard({
  questions,
  onPick,
}: {
  questions: string[];
  onPick: (question: string) => void;
}) {
  if (questions.length === 0) return null;
  return (
    <section
      aria-label="L'assistant a besoin d'une précision"
      className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3"
      data-testid="clarification"
    >
      <p className="text-xs font-bold text-amber-800">L&apos;assistant a besoin d&apos;une précision</p>
      <ul className="mt-2 space-y-1.5">
        {questions.map((question) => (
          <li key={question} className="flex flex-wrap items-center justify-between gap-2 text-sm text-amber-900">
            <span>{question}</span>
            <button
              type="button"
              onClick={() => onPick(question)}
              className="rounded-full border border-amber-300 bg-white px-3 py-1 text-[11px] font-bold text-amber-800 transition hover:bg-amber-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-600"
            >
              Répondre
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
