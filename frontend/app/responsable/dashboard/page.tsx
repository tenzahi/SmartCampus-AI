"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Calendar, CheckCircle2, Clock, Users } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";
import {
  AppointmentSlot,
  getResponsableAppointmentSlots,
} from "@/lib/api";

export default function ResponsableDashboardPage() {
  const { token } = useAuth();
  const [slots, setSlots] = useState<AppointmentSlot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [nowMs, setNowMs] = useState<number | null>(null);

  useEffect(() => {
    setNowMs(Date.now());
  }, []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    // The initial state is already loading; this also covers token changes after auth restoration.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    getResponsableAppointmentSlots(token)
      .then((data) => {
        if (active) setSlots(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Impossible de charger les créneaux d'entretien."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const total = slots.length;
  const upcoming =
    nowMs === null
      ? 0
      : slots.filter(
          (s) => new Date(s.starts_at).getTime() > nowMs && !s.is_available
        ).length;
  const available =
    nowMs === null
      ? 0
      : slots.filter(
          (s) => new Date(s.starts_at).getTime() > nowMs && s.is_available
        ).length;
  const past =
    nowMs === null
      ? 0
      : slots.filter((s) => new Date(s.starts_at).getTime() <= nowMs).length;

  const nextSlots =
    nowMs === null
      ? []
      : slots
          .filter((s) => new Date(s.starts_at).getTime() > nowMs)
          .slice(0, 5);

  return (
    <ResponsablePage
      title="Tableau de bord — Responsable NAU"
      subtitle="Vue d'ensemble de vos créneaux, rendez-vous et entretiens"
    >
      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Total créneaux
            </span>
            <Calendar className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {loading ? "—" : total}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Entretiens à venir
            </span>
            <Clock className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {loading ? "—" : upcoming}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Créneaux disponibles
            </span>
            <Users className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {loading ? "—" : available}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Créneaux passés
            </span>
            <CheckCircle2 className="h-4 w-4 text-slate-500" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {loading ? "—" : past}
          </p>
        </div>
      </div>

      <div className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">
            Prochains créneaux et rendez-vous
          </h2>
          <Link
            href="/responsable/appointments"
            className="text-sm font-medium text-blue-600 hover:text-blue-700"
          >
            Gérer les rendez-vous →
          </Link>
        </div>

        {loading ? (
          <p className="text-sm text-slate-500">Chargement en cours...</p>
        ) : nextSlots.length === 0 ? (
          <p className="text-sm text-slate-500">
            Aucun créneau à venir n&apos;est planifié pour le moment.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Date et heure</th>
                  <th className="py-2 pr-4">Lieu</th>
                  <th className="py-2">Statut</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {nextSlots.map((slot) => (
                  <tr key={slot.id}>
                    <td className="py-3 pr-4 font-medium text-slate-900">
                      {new Date(slot.starts_at).toLocaleString("fr-FR")} —{" "}
                      {new Date(slot.ends_at).toLocaleTimeString("fr-FR", {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="py-3 pr-4 text-slate-600">
                      {slot.location || "À préciser"}
                    </td>
                    <td className="py-3">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          slot.is_available
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        {slot.is_available ? "Disponible" : "Réservé"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </ResponsablePage>
  );
}
