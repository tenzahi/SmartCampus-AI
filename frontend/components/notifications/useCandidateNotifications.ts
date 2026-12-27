"use client";

import { useEffect, useState } from "react";
import { getCandidateNotifications, type CandidateNotifications } from "@/lib/api";

/** Nombre maximal de relectures pour récupérer le conseil rédigé par l'IA. */
export const ADVICE_RETRIES = 5;
export const ADVICE_RETRY_DELAY_MS = 6000;

type State = {
  data: CandidateNotifications | null;
  loading: boolean;
  error: boolean;
};

/**
 * Charge les notifications du candidat.
 *
 * Le serveur répond tout de suite avec un conseil écrit par les règles, puis
 * l'IA prépare son conseil en arrière-plan. Avec `waitForAdvice`, la page
 * relit les notifications quelques fois pour afficher le conseil de l'IA dès
 * qu'il est prêt.
 */
export function useCandidateNotifications(
  token: string | null | undefined,
  { waitForAdvice = false }: { waitForAdvice?: boolean } = {},
) {
  const [state, setState] = useState<State>({ data: null, loading: true, error: false });

  useEffect(() => {
    if (!token) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const load = async (attempt: number) => {
      try {
        const data = await getCandidateNotifications(token);
        if (!active) return;
        setState({ data, loading: false, error: false });
        const adviceStillPending =
          data.conseil.source === "regles" && data.notifications.length > 0;
        if (waitForAdvice && adviceStillPending && attempt < ADVICE_RETRIES) {
          timer = setTimeout(() => void load(attempt + 1), ADVICE_RETRY_DELAY_MS);
        }
      } catch {
        if (active) setState((previous) => ({ ...previous, loading: false, error: true }));
      }
    };

    void load(0);
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [token, waitForAdvice]);

  return state;
}
