"use client";

import type { ReactNode } from "react";
import { ApiError } from "@/lib/api";

export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return "Impossible de contacter le serveur. Vérifiez votre connexion réseau.";
    if (error.status === 401) return "Votre session a expiré. Reconnectez-vous pour continuer.";
    if (error.status === 403) return "Vous n'avez pas l'autorisation d'accéder à ces informations.";
    if (error.status === 404) return "Cette ressource est introuvable.";
    return error.message;
  }
  return "Une erreur inattendue est survenue.";
}

export function LoadingBlock({ label = "Chargement…", rows = 3 }: { label?: string; rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="h-24 animate-pulse rounded-2xl bg-slate-100" />
      ))}
    </div>
  );
}

export function ErrorBlock({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-rose-800">
      <p className="text-sm font-semibold">Une erreur est survenue</p>
      <p className="mt-1 text-sm">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-full bg-rose-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-rose-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-600"
        >
          Réessayer
        </button>
      )}
    </div>
  );
}

export function EmptyBlock({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-8 text-center">
      <p className="text-sm font-semibold text-slate-700">{title}</p>
      {children && <div className="mt-2 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function NotProvided({ label }: { label: string }) {
  return (
    <p className="text-sm text-slate-500">
      <span className="font-semibold text-slate-600">{label} :</span> <em>Non renseigné</em>
    </p>
  );
}
