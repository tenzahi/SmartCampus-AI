"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarDays, MapPin, RefreshCw } from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import {
  ApiError,
  AppointmentSlot,
  CandidateAppointment,
  bookCandidateAppointment,
  cancelCandidateAppointment,
  listAvailableAppointmentSlots,
  listCandidateAppointments,
} from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

/** Fuseau d'affichage de l'établissement. */
const DISPLAY_TIME_ZONE = "Africa/Tunis";

function formatDateTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: DISPLAY_TIME_ZONE,
      }).format(date);
}

function formatTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "--:--"
    : new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: DISPLAY_TIME_ZONE }).format(date);
}

/** Clé de jour (AAAA-MM-JJ) dans le fuseau de l'établissement. */
function dayKey(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "invalid"
    : new Intl.DateTimeFormat("en-CA", { timeZone: DISPLAY_TIME_ZONE }).format(date);
}

function formatDay(key: string, sample: string) {
  if (key === "invalid") return "Date indisponible";
  return new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: DISPLAY_TIME_ZONE }).format(new Date(sample));
}

function appointmentStatus(status: CandidateAppointment["status"]) {
  switch (status) {
    case "pending":
      return "En attente de confirmation";
    case "confirmed":
      return "Confirmé";
    case "cancelled":
      return "Annulé";
  }
}

/** 404/409/422 : le créneau n'est plus réservable (pris par un autre candidat, retiré ou passé). */
function isSlotGone(cause: unknown) {
  return cause instanceof ApiError && [404, 409, 422].includes(cause.status);
}

type Booked = { appointmentId: number; startsAt: string; endsAt: string; location: string | null; status: CandidateAppointment["status"] };

export default function CandidateAppointmentsPage() {
  const { token } = useAuth();
  const [appointments, setAppointments] = useState<CandidateAppointment[]>([]);
  const [slots, setSlots] = useState<AppointmentSlot[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionId, setActionId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState("");
  const [notes, setNotes] = useState("");
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [pendingSlot, setPendingSlot] = useState<AppointmentSlot | null>(null);
  const [pendingCancel, setPendingCancel] = useState<CandidateAppointment | null>(null);
  const [booked, setBooked] = useState<Booked | null>(null);

  const loadAppointments = useCallback(
    async (options: { keepMessages?: boolean } = {}) => {
      if (!token) return;
      setLoading(true);
      if (!options.keepMessages) {
        setError("");
        setConflict(false);
      }
      try {
        const [candidateAppointments, availableSlots] = await Promise.all([
          listCandidateAppointments(token),
          listAvailableAppointmentSlots(token),
        ]);
        setAppointments(candidateAppointments);
        setSlots(availableSlots);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Impossible de charger vos rendez-vous.");
      } finally {
        setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => void loadAppointments(), 0);
    return () => window.clearTimeout(timer);
  }, [loadAppointments]);

  const days = useMemo(() => {
    const byDay = new Map<string, AppointmentSlot[]>();
    for (const slot of [...slots].sort((a, b) => a.starts_at.localeCompare(b.starts_at))) {
      const key = dayKey(slot.starts_at);
      byDay.set(key, [...(byDay.get(key) ?? []), slot]);
    }
    return [...byDay.entries()];
  }, [slots]);

  // Le jour sélectionné disparaît (créneaux réservés) : on revient au premier jour disponible.
  const activeDay = days.some(([key]) => key === selectedDay) ? selectedDay : (days[0]?.[0] ?? null);
  const daySlots = days.find(([key]) => key === activeDay)?.[1] ?? [];

  async function confirmBooking() {
    const slot = pendingSlot;
    if (!token || !slot || actionId !== null) return;
    setActionId(slot.id);
    setError("");
    setConflict(false);
    setNotice("");
    setBooked(null);
    try {
      // La confirmation n'est affichée qu'APRÈS la réponse du backend.
      const created = await bookCandidateAppointment({ slot_id: slot.id, notes: notes.trim() || null }, token);
      setBooked({
        appointmentId: created.id,
        startsAt: slot.starts_at,
        endsAt: slot.ends_at,
        location: slot.location,
        status: created.status ?? "pending",
      });
      setPendingSlot(null);
      setNotes("");
      setNotice("Votre demande de rendez-vous a été envoyée.");
      await loadAppointments({ keepMessages: true });
    } catch (cause) {
      setPendingSlot(null);
      if (isSlotGone(cause)) {
        setConflict(true);
        setError(
          "Ce créneau n’est plus disponible : il vient d’être réservé par un autre candidat ou retiré. " +
            "Les disponibilités ont été actualisées, choisissez un autre créneau.",
        );
        await loadAppointments({ keepMessages: true });
      } else {
        setError(cause instanceof Error ? cause.message : "Impossible de réserver ce créneau.");
      }
    } finally {
      setActionId(null);
    }
  }

  async function confirmCancel() {
    const appointment = pendingCancel;
    if (!token || !appointment || actionId !== null || appointment.status === "cancelled") return;
    setActionId(appointment.id);
    setError("");
    setConflict(false);
    setNotice("");
    setBooked(null);
    try {
      await cancelCandidateAppointment(appointment.id, token);
      setPendingCancel(null);
      setNotice("Votre rendez-vous a été annulé.");
      await loadAppointments({ keepMessages: true });
    } catch (cause) {
      setPendingCancel(null);
      setError(cause instanceof Error ? cause.message : "Impossible d’annuler ce rendez-vous.");
    } finally {
      setActionId(null);
    }
  }

  return (
    <CandidatePage title="Mes rendez-vous" description="Consultez vos rendez-vous et réservez un créneau disponible.">
      <div className="space-y-6">
        {error && (
          <div role="alert" className={`rounded-xl border px-4 py-3 text-sm ${conflict ? "border-amber-200 bg-amber-50 text-amber-900" : "border-rose-200 bg-rose-50 text-rose-800"}`}>
            {error}
          </div>
        )}
        {notice && (
          <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        )}
        {booked && (
          <section aria-label="Confirmation de réservation" className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5">
            <h2 className="text-base font-semibold text-emerald-900">Réservation enregistrée</h2>
            <p className="mt-1 text-sm text-emerald-900">
              {formatDateTime(booked.startsAt)} — {formatTime(booked.endsAt)} · {booked.location || "Lieu à préciser"}
            </p>
            <p className="mt-1 text-xs text-emerald-800">Rendez-vous n° {booked.appointmentId} · {appointmentStatus(booked.status)}</p>
          </section>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Mes rendez-vous</h2>
              <p className="mt-1 text-sm text-slate-500">Les réservations restent associées à votre compte candidat.</p>
            </div>
            <button
              type="button"
              onClick={() => void loadAppointments()}
              disabled={loading}
              className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className="h-4 w-4" />
              Actualiser
            </button>
          </div>

          {loading ? (
            <p role="status" className="py-6 text-sm text-slate-500">Chargement de vos rendez-vous…</p>
          ) : appointments.length === 0 ? (
            <p className="py-6 text-sm text-slate-500">Vous n’avez pas encore de rendez-vous.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {appointments.map((appointment) => (
                <li key={appointment.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900">{formatDateTime(appointment.starts_at)}</p>
                    <p className="mt-1 text-sm text-slate-600">Fin : {formatDateTime(appointment.ends_at)}</p>
                    <p className="mt-1 flex items-center gap-1 text-sm text-slate-500">
                      <MapPin className="h-3.5 w-3.5" />
                      {appointment.location || "Lieu à préciser"}
                    </p>
                    <p className="mt-2 text-xs font-medium text-slate-600">{appointmentStatus(appointment.status)}</p>
                  </div>
                  {appointment.status !== "cancelled" &&
                    (pendingCancel?.id === appointment.id ? (
                      <div role="group" aria-label="Confirmer l’annulation" className="flex flex-wrap items-center gap-2">
                        <span className="text-sm text-slate-700">Annuler ce rendez-vous ?</span>
                        <button type="button" disabled={actionId !== null} onClick={() => void confirmCancel()}
                          className="min-h-10 rounded-lg bg-rose-600 px-3 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50">
                          {actionId === appointment.id ? "Annulation…" : "Oui, annuler"}
                        </button>
                        <button type="button" onClick={() => setPendingCancel(null)}
                          className="min-h-10 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                          Conserver
                        </button>
                      </div>
                    ) : (
                      <button type="button" disabled={actionId !== null} onClick={() => setPendingCancel(appointment)}
                        className="min-h-10 rounded-lg border border-rose-200 px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50">
                        Annuler le rendez-vous
                      </button>
                    ))}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex items-center gap-2">
            <CalendarDays className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">Créneaux disponibles</h2>
          </div>
          <label className="mb-4 block max-w-xl text-sm font-medium text-slate-700">
            Note pour le responsable (facultative)
            <textarea
              value={notes}
              maxLength={2000}
              onChange={(event) => setNotes(event.target.value)}
              rows={2}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
            />
          </label>

          {loading ? (
            <p role="status" className="py-4 text-sm text-slate-500">Chargement des créneaux…</p>
          ) : slots.length === 0 ? (
            <p className="py-4 text-sm text-slate-500">Aucun créneau n’est disponible pour le moment.</p>
          ) : (
            <>
              <div role="tablist" aria-label="Jours disponibles" className="mb-4 flex flex-wrap gap-2">
                {days.map(([key, list]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={key === activeDay}
                    onClick={() => { setSelectedDay(key); setPendingSlot(null); }}
                    className={`rounded-full border px-4 py-2 text-sm font-medium capitalize transition ${
                      key === activeDay ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-700 hover:bg-indigo-50"
                    }`}
                  >
                    {formatDay(key, list[0].starts_at)}
                    <span className="ml-1 text-xs opacity-80">({list.length})</span>
                  </button>
                ))}
              </div>

              <ul className="divide-y divide-slate-100">
                {daySlots.map((slot) => (
                  <li key={slot.id} className="py-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div>
                        <p className="font-medium text-slate-900">
                          {formatTime(slot.starts_at)} — {formatTime(slot.ends_at)}
                        </p>
                        <p className="mt-1 flex items-center gap-1 text-sm text-slate-500">
                          <MapPin className="h-3.5 w-3.5" />
                          {slot.location || "Lieu à préciser"}
                        </p>
                      </div>
                      {pendingSlot?.id !== slot.id && (
                        <button type="button" disabled={actionId !== null} onClick={() => setPendingSlot(slot)}
                          className="min-h-10 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">
                          Réserver ce créneau
                        </button>
                      )}
                    </div>
                    {pendingSlot?.id === slot.id && (
                      <div role="group" aria-label="Confirmer la réservation" className="mt-3 rounded-xl border border-indigo-200 bg-indigo-50 p-4">
                        <p className="text-sm font-semibold text-indigo-900">
                          Confirmer la réservation du {formatDateTime(slot.starts_at)} ?
                        </p>
                        <p className="mt-1 text-xs text-indigo-800">Lieu : {slot.location || "à préciser"}{notes.trim() ? " · votre note sera transmise" : ""}</p>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <button type="button" disabled={actionId !== null} onClick={() => void confirmBooking()}
                            className="min-h-10 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">
                            {actionId === slot.id ? "Réservation…" : "Confirmer la réservation"}
                          </button>
                          <button type="button" onClick={() => setPendingSlot(null)} disabled={actionId !== null}
                            className="min-h-10 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                            Choisir un autre créneau
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </div>
    </CandidatePage>
  );
}
