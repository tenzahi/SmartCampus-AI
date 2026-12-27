"use client";

import type { ChatSource } from "@/lib/api";

/** Sources documentaires réellement utilisées par une réponse (jamais fabriquées). */
export default function MessageSources({ sources }: { sources: ChatSource[] }) {
  if (sources.length === 0) {
    return (
      <p className="mt-2 text-[11px] text-slate-400" data-testid="no-sources">
        Aucune source documentaire n&apos;a été utilisée pour cette réponse.
      </p>
    );
  }
  return (
    <section aria-label="Sources de la réponse" className="mt-3 border-t border-slate-100 pt-3" data-testid="sources">
      <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-slate-500">
        Sources ({sources.length})
      </p>
      <ul className="space-y-2">
        {sources.map((source) => (
          <li key={`${source.numero}-${source.document}`} className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
            <details>
              <summary className="cursor-pointer font-semibold text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-500">
                <span className="mr-1 rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-bold text-indigo-700">[{source.numero}]</span>
                {source.document}
                <span className="font-normal text-slate-500">
                  {source.page != null && ` · page ${source.page}`}
                  {source.etablissement && ` · ${source.etablissement}`}
                </span>
              </summary>
              <blockquote className="mt-2 border-l-2 border-indigo-200 pl-3 italic text-slate-500">
                {source.extrait}
              </blockquote>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
