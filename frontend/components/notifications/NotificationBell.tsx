"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { Bell, X } from "lucide-react";
import { useCandidateNotifications } from "./useCandidateNotifications";
import { NotificationTypeIcon, PRIORITY_STYLES } from "./notificationStyles";

const MAX_IN_PANEL = 5;

/** Cloche de l'en-tête candidat : badge + aperçu des notifications les plus urgentes. */
export default function NotificationBell({ token }: { token: string | null | undefined }) {
  const { data, error } = useCandidateNotifications(token);
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (!wrapperRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (!token || (error && !data)) return null;

  const notifications = data?.notifications ?? [];
  const total = notifications.length;
  const urgent = data?.compteur.haute ?? 0;
  const label =
    total === 0
      ? "Notifications : aucune notification"
      : `Notifications : ${total} à suivre${urgent ? `, dont ${urgent} urgente${urgent > 1 ? "s" : ""}` : ""}`;

  return (
    <div ref={wrapperRef} className="relative shrink-0">
      <button
        ref={buttonRef}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="relative flex h-10 w-10 items-center justify-center rounded-full text-slate-600 transition hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
      >
        <Bell className="h-[18px] w-[18px]" aria-hidden="true" />
        {total > 0 && (
          <span
            aria-hidden="true"
            className={`absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[11px] font-bold text-white ring-2 ring-white ${
              urgent > 0 ? "bg-rose-600" : "bg-indigo-600"
            }`}
          >
            {total > 9 ? "9+" : total}
          </span>
        )}
      </button>

      {open && (
        <div
          id={panelId}
          role="region"
          aria-label="Aperçu des notifications"
          className="absolute right-0 top-12 z-50 w-[min(22rem,calc(100vw-1.5rem))] overflow-hidden rounded-2xl border border-[#eeecfa] bg-white shadow-xl shadow-indigo-950/10"
        >
          <div className="flex items-center justify-between border-b border-[#f0eefb] px-4 py-3">
            <p className="text-sm font-semibold text-[#1c1838]">Notifications</p>
            <button
              type="button"
              aria-label="Fermer les notifications"
              onClick={() => setOpen(false)}
              className="flex h-7 w-7 items-center justify-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {!data ? (
            <p role="status" className="px-4 py-5 text-sm text-slate-500">Chargement…</p>
          ) : total === 0 ? (
            <p className="px-4 py-5 text-sm text-slate-500">Rien à faire pour l’instant : votre dossier est à jour.</p>
          ) : (
            <ul className="max-h-[60vh] divide-y divide-[#f4f2fc] overflow-y-auto">
              {notifications.slice(0, MAX_IN_PANEL).map((notification) => {
                const priority = PRIORITY_STYLES[notification.priorite];
                return (
                  <li key={notification.id} className="flex gap-3 px-4 py-3">
                    <NotificationTypeIcon type={notification.type} size="sm" />
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-1.5 text-sm font-semibold text-[#1c1838]">
                        <span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full ${priority.dot}`} />
                        <span className="truncate">{notification.titre}</span>
                        <span className="sr-only">({priority.label})</span>
                      </p>
                      <p className="mt-0.5 line-clamp-2 text-xs leading-5 text-slate-500">{notification.message}</p>
                      {notification.action && (
                        <Link
                          href={notification.action.lien}
                          onClick={() => setOpen(false)}
                          className="mt-1 inline-flex text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                        >
                          {notification.action.libelle}
                        </Link>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          <Link
            href="/candidate/dashboard#notifications"
            onClick={() => setOpen(false)}
            className="block border-t border-[#f0eefb] px-4 py-3 text-center text-sm font-semibold text-indigo-600 hover:bg-indigo-50/60"
          >
            Voir toutes les notifications et le conseil
          </Link>
        </div>
      )}
    </div>
  );
}
