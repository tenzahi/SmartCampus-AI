"use client";

import Link from "next/link";
import { BellRing, CircleCheck, Sparkles } from "lucide-react";
import { useCandidateNotifications } from "./useCandidateNotifications";
import { NotificationTypeIcon, PRIORITY_STYLES } from "./notificationStyles";

/**
 * Carte « Notifications du candidat » du tableau de bord : conseil
 * personnalisé, puis les notifications de la plus urgente à la moins urgente.
 */
export default function CandidateNotificationsCard({ token }: { token: string | null | undefined }) {
  const { data, loading, error } = useCandidateNotifications(token, { waitForAdvice: true });

  const notifications = data?.notifications ?? [];
  const urgent = data?.compteur.haute ?? 0;

  return (
    <section
      id="notifications"
      aria-labelledby="candidate-notifications-title"
      className="sc-card scroll-mt-28 overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pb-3 pt-5">
        <h2
          id="candidate-notifications-title"
          className="flex items-center gap-2 text-base font-semibold text-[#1c1838]"
        >
          <BellRing className="h-5 w-5 text-indigo-600" aria-hidden="true" />
          Notifications du candidat
        </h2>
        {data && notifications.length > 0 && (
          <p className="text-sm text-slate-500">
            {notifications.length} à suivre
            {urgent > 0 && (
              <span className="font-semibold text-rose-700"> · {urgent} urgente{urgent > 1 ? "s" : ""}</span>
            )}
          </p>
        )}
      </div>

      {loading && !data ? (
        <p role="status" className="px-6 pb-6 text-sm text-slate-500">
          Analyse de votre dossier…
        </p>
      ) : error && !data ? (
        <p role="alert" className="px-6 pb-6 text-sm text-rose-700">
          Impossible de charger vos notifications pour le moment. Réessayez dans quelques instants.
        </p>
      ) : data ? (
        <div className="space-y-4 px-6 pb-6">
          {/* Conseil personnalisé */}
          <div className="flex items-start gap-3 rounded-2xl bg-gradient-to-r from-indigo-50 to-violet-50 p-4">
            <span className="sc-rail-logo flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold text-[#1c1838]">
                Conseil personnalisé
                <span className="whitespace-nowrap rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                  {data.conseil.source === "ia" ? "Rédigé par l’IA" : "Conseil automatique"}
                </span>
              </p>
              <p className="mt-1 text-sm leading-6 text-slate-600" aria-live="polite">
                {data.conseil.message}
              </p>
            </div>
          </div>

          {notifications.length === 0 ? (
            <div className="flex items-center gap-3 rounded-2xl border border-emerald-100 bg-emerald-50/60 p-4">
              <CircleCheck className="h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
              <p className="text-sm text-emerald-900">Rien à faire pour l’instant : votre dossier est à jour.</p>
            </div>
          ) : (
            <ul className="space-y-3">
              {notifications.map((notification) => {
                const priority = PRIORITY_STYLES[notification.priorite];
                return (
                  <li
                    key={notification.id}
                    className="relative flex flex-col gap-3 overflow-hidden rounded-2xl border border-[#eeecfa] bg-white py-4 pl-5 pr-4 sm:flex-row sm:items-center"
                  >
                    <span aria-hidden="true" className={`absolute inset-y-0 left-0 w-1 ${priority.strip}`} />
                    <div className="flex min-w-0 flex-1 items-start gap-3">
                      <NotificationTypeIcon type={notification.type} />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-[#1c1838]">{notification.titre}</h3>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${priority.badge}`}
                          >
                            {priority.label}
                          </span>
                        </div>
                        <p className="mt-1 text-sm leading-6 text-slate-600">{notification.message}</p>
                      </div>
                    </div>
                    {notification.action && (
                      <Link
                        href={notification.action.lien}
                        className="sc-btn-primary shrink-0 self-start rounded-full px-4 py-2 text-sm font-semibold sm:self-center"
                      >
                        {notification.action.libelle}
                      </Link>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : null}
    </section>
  );
}
