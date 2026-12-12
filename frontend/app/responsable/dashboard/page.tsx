"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Calendar, CheckCircle2, Clock, Users } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { HeroBanner } from "@/components/ui/Showcase";
import { SectionCard, StatCard, StatusBadge } from "@/components/ui/ResponsableUI";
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
    if (!token) return;
    let active = true;
    getResponsableAppointmentSlots(token)
      .then((data) => {
        if (active) {
          setSlots(data);
          setNowMs(Date.now());
        }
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
          .sort(
            (a, b) =>
              new Date(a.starts_at).getTime() - new Date(b.starts_at).getTime(),
          )
          .slice(0, 5);

  return (
    <ResponsablePage
      title="Tableau de bord — Responsable"
      subtitle="Vue d'ensemble de vos créneaux, rendez-vous et entretiens"
      showHeader={false}
    >
      <HeroBanner
        eyebrow="Espace Responsable NAU"
        title="Pilotez les admissions"
        highlight="en un coup d’œil"
        description="Créneaux, rendez-vous, dossiers des candidats, équivalences et entretiens : tout votre suivi au même endroit."
        actions={
          <>
            <Link href="/responsable/candidates" className="sc-btn-light rounded-full px-5 py-2.5 text-sm font-semibold">
              Voir les candidats
            </Link>
            <Link href="/responsable/appointments" className="sc-glass inline-flex items-center rounded-full px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/25">
              Gérer les rendez-vous
            </Link>
          </>
        }
      />
      {error && (
        <div
          role="alert"
          className="mb-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total créneaux"
          value={loading || error ? "—" : total}
          icon={<Calendar className="h-6 w-6" />}
          accent="indigo"
        />
        <StatCard
          label="Entretiens à venir"
          value={loading || error ? "—" : upcoming}
          icon={<Clock className="h-6 w-6" />}
          accent="amber"
        />
        <StatCard
          label="Créneaux disponibles"
          value={loading || error ? "—" : available}
          icon={<Users className="h-6 w-6" />}
          accent="emerald"
        />
        <StatCard
          label="Créneaux passés"
          value={loading || error ? "—" : past}
          icon={<CheckCircle2 className="h-6 w-6" />}
          accent="slate"
        />
      </div>

      <div className="mt-6">
        <SectionCard
          title="Prochains créneaux et rendez-vous"
          subtitle="Créneaux planifiés à venir"
          action={
            <Link
              href="/responsable/appointments"
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
            >
              Gérer les rendez-vous
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {loading ? (
            <p className="text-sm text-slate-500">Chargement en cours...</p>
          ) : error ? (
            <p className="text-sm text-slate-500">
              Les créneaux ne peuvent pas être affichés pour le moment.
            </p>
          ) : nextSlots.length === 0 ? (
            <p className="text-sm text-slate-500">
              Aucun créneau à venir n&apos;est planifié pour le moment.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 pr-4">Date et heure</th>
                    <th className="py-3 pr-4">Lieu</th>
                    <th className="py-3">Statut</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {nextSlots.map((slot) => (
                    <tr
                      key={slot.id}
                      className="transition-colors hover:bg-slate-50/70"
                    >
                      <td className="py-3.5 pr-4 font-medium text-[#172033]">
                        {new Date(slot.starts_at).toLocaleString("fr-FR")} —{" "}
                        {new Date(slot.ends_at).toLocaleTimeString("fr-FR", {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </td>
                      <td className="py-3.5 pr-4 text-slate-600">
                        {slot.location || "À préciser"}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge
                          variant={slot.is_available ? "success" : "warning"}
                        >
                          {slot.is_available ? "Disponible" : "Réservé"}
                        </StatusBadge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>
      </div>
    </ResponsablePage>
  );
}
